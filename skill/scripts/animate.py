# -*- coding: utf-8 -*-
"""
逐笔动画渲染器
==============
把 shot.json + timeline.json 渲染成竖版 mp4 片段。

渲染策略：
  * 按 scale 倍超采样绘制（PIL 不做抗锯齿），再 LANCZOS 缩回目标尺寸
  * 逐帧通过 rawvideo 管道直接喂给 ffmpeg，不落中间 PNG（快且不占磁盘）
  * 文字抖动用「每元素固定种子」，保证帧间稳定、不闪

产出 mp4 不含字幕 —— 字幕由流水线末端统一烧录，避免重复。
"""
import argparse
import math
from functools import lru_cache
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageDraw  # noqa: E402
from ffmpeg_util import ffmpeg_exe  # noqa: E402

from sketch import THEMES, Fonts, build_element, draw_element, draw_pencil, pick_font  # noqa: E402
from overlay import build_captions, draw_captions, draw_header, draw_watermark  # noqa: E402
import safe_area  # noqa: E402
from timeline import progress_at  # noqa: E402

FFMPEG = ffmpeg_exe()


def build_shot(shot, font=None):
    theme = THEMES[shot.get("theme", "ink")]
    rng = random.Random(shot.get("seed", 11))
    fonts = Fonts(font or pick_font(shot.get("font")))
    seed=shot.get("seed",11)
    elems = [build_element(e, theme, random.Random(seed*1000+i) if e.get("motion") or e.get("keyframes") else rng)
             for i,e in enumerate(shot.get("elements", []))]
    return theme, fonts, elems


@lru_cache(maxsize=192)
def _motion_element(spec_json, theme_id, seed, tick):
    from stickman_style import motion_spec
    spec=motion_spec(json.loads(spec_json), tick/15)
    return build_element(spec,THEMES[theme_id],random.Random(seed))


def _camera(img, camera, fraction, bg):
    if camera not in ("zoom_in","zoom_out","pan_left","pan_right","closeup"): return img
    f=max(0,min(1,fraction)); f=f*f*(3-2*f)
    w,h=img.size
    z=1+(.10 if camera=="closeup" else .055)*(1-f if camera=="zoom_out" else f)
    if camera in ("pan_left","pan_right"): z=1.045
    nw,nh=round(w*z),round(h*z)
    large=img.resize((nw,nh),Image.Resampling.BICUBIC)
    x=(nw-w)/2
    if camera in ("pan_left","pan_right"): x=(nw-w)*(f if camera=="pan_right" else 1-f)
    y=(nh-h)/2
    return large.crop((round(x),round(y),round(x)+w,round(y)+h))


PENCIL_HOLD = 0.45      # giây: bút nằm chờ ở chỗ vừa vẽ trước khi nhấc khỏi khung
PENCIL_JUMP = 80.0      # px: nhảy xa hơn mức này thì bút "bay" sang chỗ mới qua vài khung
FADE_OUT = 0.3          # giây: cuối mỗi cảnh hình vẽ mờ dần về nền giấy


def compose_frame(shot, timeline, theme, fonts, elems, captions, t, scale,
                  pen=None, end=None):
    """Vẽ một khung: phần tử -> bút chì -> (mờ dần cuối cảnh) -> header, phụ đề.

    pen: dict trạng thái bút giữa các khung liên tiếp (None khi xem trước 1 khung).
    end: thời điểm kết thúc cảnh, để làm hiệu ứng mờ dần.
    """
    lay = safe_area.layout(shot)
    W, H = shot.get("size") or lay["size"]
    seed = shot.get("seed", 11)
    img = Image.new("RGB", (int(W * scale), int(H * scale)), theme["bg"])
    # vùng an toàn: hình vẽ lên một lớp thu nhỏ k lần (nét, chữ thu theo) rồi đặt vào giữa vùng không bị che
    k = lay["k"]
    layer = img if k == 1.0 else Image.new("RGB", (int(1080 * scale * k), int(1920 * scale * k)), theme["bg"])
    draw = ImageDraw.Draw(layer)
    prog = progress_at(timeline, t)
    tip = None
    items={it["i"]:it for it in timeline.get("items",[])}
    for i, el in enumerate(elems):
        pr = prog.get(i, 0.0)
        if pr <= 0.0:
            continue
        if pr >= 1 and el.kind=="stick" and (el.spec.get("motion") or el.spec.get("keyframes")) and t < 100:
            it=items.get(i,{})
            elapsed=max(0,t-it.get("start",0)-it.get("dur",0))
            if elapsed>=1/15:
                el=_motion_element(json.dumps(el.spec,sort_keys=True),shot.get("theme","ink"),seed*1000+i,int(elapsed*15))
        p = draw_element(draw, el, pr, fonts, scale * k, theme, random.Random(seed * 1000 + i))
        if p is not None:
            tip = p
    if pen is not None:
        if tip is not None:
            last = pen.get("pos")
            if last is not None and pen.get("t", -9) >= t - PENCIL_HOLD and                     ((tip[0] - last[0]) ** 2 + (tip[1] - last[1]) ** 2) ** 0.5 > PENCIL_JUMP:
                tip = (last[0] + (tip[0] - last[0]) * 0.55, last[1] + (tip[1] - last[1]) * 0.55)
            pen["pos"], pen["t"] = tip, t
        elif pen.get("pos") is not None and t - pen.get("t", -9) < PENCIL_HOLD:
            tip = pen["pos"]
    if tip is not None and shot.get("pencil", True):
        draw_pencil(draw, tip, scale * k)
    if layer is not img:
        img.paste(layer, (int(round(lay["ox"] * scale)), int(round(lay["oy"] * scale))))
    camera=next((e.get("camera") for e in shot.get("elements",[]) if e.get("camera")),None)
    if camera and t<100:
        img=_camera(img,camera,t/max(.1,timeline.get("total",1)),theme["bg"])
    if end is not None and t > end - FADE_OUT:
        a = min(1.0, (t - (end - FADE_OUT)) / FADE_OUT)
        img = Image.blend(img, Image.new("RGB", img.size, theme["bg"]), a * a)
    draw = ImageDraw.Draw(img)
    draw_header(draw, shot.get("header"), scale, theme, y=lay["header_y"], center_x=W/2)
    draw_captions(draw, captions, t, scale, theme, y=lay["cap_y"], max_w=lay["cap_w"], center_x=W/2)
    # logo góc vẽ sau cùng nhưng nằm DƯỚI nội dung: chỗ có hình / chữ trong ô logo thì khoét logo (overlay.knockout)
    draw_watermark(img, shot.get("watermark"), scale, theme["bg"], size=safe_area.WATERMARK_H,
                   margin=lay["wm_right"], y=lay["wm_y"])
    if scale != 1.0:
        img = img.resize((W, H), Image.LANCZOS)
    return img


def render(shot, timeline, out_mp4, voice_audio=None, scale=2.0, fps=30,
           tail=0.8, crf=20, preset="medium", log=print, voice_info=None, fade=True,
           on_frame=None, sfx=0.0, sfx_dirs=()):
    """on_frame(fi, nframes, img): gọi sau mỗi khung (báo tiến độ / ảnh xem trước).
    Nếu callback ném exception (vd. người dùng huỷ), render dừng và exception lan ra.
    sfx: âm lượng hiệu ứng gắn theo phần tử (0 = tắt, 1 = mức chuẩn). sfx_dirs: thư mục tiếng riêng của dự án."""
    theme, fonts, elems = build_shot(shot)
    captions = build_captions(voice_info, shot.get("keywords", []), shot.get("captions")) if voice_info else []
    W, H = shot.get("size", [1080, 1920])
    seed = shot.get("seed", 11)
    total = float(timeline["total"]) + float(tail)
    nframes = max(2, int(round(total * fps)))

    # 注意：不要用 -shortest。它配合「stdin 喂 rawvideo」会在音频输入读完时
    # 提前判停（实测只编出 1.07s 就 BrokenPipe）。用输出端 -t 显式定时长，
    # 音频再用 apad 补齐，这样视频一定按帧数走完。
    cmd = [FFMPEG, "-y", "-nostats", "-loglevel", "error",
           "-f", "rawvideo", "-pixel_format", "rgb24",
           "-video_size", "%dx%d" % (W, H), "-framerate", str(fps), "-i", "-"]
    if voice_audio:
        cmd += ["-i", voice_audio]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", str(crf), "-preset", preset, "-threads", str(max(1,int(os.environ.get("VIDEO_FFMPEG_THREADS","2"))))]
    if voice_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-af", "apad"]
    cmd += ["-t", "%.3f" % total, "-movflags", "+faststart", out_mp4]

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    log("渲染 %d 帧 @ %dfps（%.2fs）…" % (nframes, fps, total))

    # stderr 必须落盘：6MB/帧的管道流量下，若 stderr 走 PIPE 且不实时读，
    # 缓冲区填满会让 ffmpeg 停止消费 stdin，进而死锁。
    # 日志名带上输出名做区分 —— 多镜并行渲染时共用一个文件名会互相覆盖。
    outdir = os.path.dirname(os.path.abspath(out_mp4))
    err_path = os.path.join(
        outdir, "_ffmpeg_err_%s.log"
        % os.path.splitext(os.path.basename(out_mp4))[0])
    err_f = open(err_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=err_f)

    pen = {}
    written = 0
    broken = False
    try:
        for fi in range(nframes):
            t = fi / float(fps)
            img = compose_frame(shot, timeline, theme, fonts, elems, captions, t, scale,
                                pen=pen, end=total if fade else None)
            try:
                proc.stdin.write(img.tobytes())
                written += 1
            except BrokenPipeError:
                broken = True
                break
            if on_frame is not None:
                on_frame(fi, nframes, img)
            if (fi + 1) % 60 == 0 or fi + 1 == nframes:
                log("  帧 %d/%d" % (fi + 1, nframes))
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.wait()
        err_f.close()

    with open(err_path, "rb") as f:
        err = f.read().decode("utf-8", "ignore")
    if os.path.exists(err_path) and not err.strip():
        # 清理只是顺手，失败不能影响渲染结果（Windows 上沙箱的删除可能被拦）
        try:
            os.remove(err_path)
        except OSError:
            pass

    if proc.returncode != 0 or broken:
        raise RuntimeError(
            "ffmpeg 失败（已写入 %d/%d 帧，BrokenPipe=%s）:\n%s"
            % (written, nframes, broken, err[-3000:]))
    if sfx > 0:
        import sfx as sfx_lib
        track = sfx_lib.shot_track(shot.get("elements", []), timeline, total, sfx, sfx_dirs, voice=voice_audio)
        if track is not None:
            mix_sfx(out_mp4, voice_audio, track, total)
    log("完成 -> %s" % out_mp4)
    return {"output": out_mp4, "frames": nframes, "fps": fps,
            "duration": round(total, 3)}


def mix_sfx(mp4, voice_audio, track, total):
    """Thay âm thanh của mp4 bằng giọng đọc + rãnh hiệu ứng (giữ nguyên hình, không mã hoá lại).

    Giọng lấy từ tệp gốc chứ không từ mp4, để chỉ nén AAC một lần."""
    import sfx
    wav = os.path.splitext(mp4)[0] + ".sfx.wav"
    sfx.write_wav(wav, track)
    tmp = os.path.splitext(mp4)[0] + ".mix.mp4"
    cmd = [FFMPEG, "-y", "-nostats", "-loglevel", "error", "-i", mp4]
    if voice_audio:
        cmd += ["-i", voice_audio, "-i", wav, "-filter_complex",
                "[1:a][2:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:level=disabled[a]", "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-i", wav, "-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % total,
            "-movflags", "+faststart", tmp]
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        os.remove(wav)
    except OSError:
        pass
    if r.returncode != 0:
        raise RuntimeError("ffmpeg trộn hiệu ứng âm thanh thất bại:\n"
                           + (r.stderr or b"").decode("utf-8", "ignore")[-2000:])
    os.replace(tmp, mp4)


def render_preview(shot, timeline, t, out_png, scale=2.0, voice_info=None):
    """渲染指定时刻的单帧 PNG，用于快速校对。"""
    theme, fonts, elems = build_shot(shot)
    captions = build_captions(voice_info, shot.get("keywords", []), shot.get("captions")) if voice_info else []
    img = compose_frame(shot, timeline, theme, fonts, elems, captions, t, scale)
    img.save(out_png)
    return out_png


def main():
    ap = argparse.ArgumentParser(description="逐笔动画渲染 -> 竖版 mp4")
    ap.add_argument("shot")
    ap.add_argument("timeline")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--audio", default=None, help="配音 mp3；留空则输出无声片")
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--tail", type=float, default=0.8)
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--preview", type=float, default=None,
                    help="只渲染某一时刻的 PNG，不合成视频")
    ap.add_argument("--preview-out", default="frame-preview.png")
    ap.add_argument("--voice-json", default=None,
                    help="voice.json để vẽ phụ đề karaoke; mặc định lấy cạnh timeline")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--sfx", type=float, default=0.0,
                    help="âm lượng tiếng pop khi chữ chính hiện ra (0 = tắt, 1 = chuẩn)")
    a = ap.parse_args()

    with open(a.shot, encoding="utf-8") as f:
        shot = json.load(f)
    with open(a.timeline, encoding="utf-8") as f:
        tl = json.load(f)
    if a.fps:
        shot.setdefault("fps", a.fps)

    vpath = a.voice_json or os.path.join(os.path.dirname(os.path.abspath(a.timeline)), "voice.json")
    vinfo = None
    if os.path.exists(vpath) and not a.no_captions:
        with open(vpath, encoding="utf-8") as f:
            vinfo = json.load(f)

    if a.preview is not None:
        p = render_preview(shot, tl, a.preview, a.preview_out, scale=a.scale, voice_info=vinfo)
        print("OK ->", p)
        return

    audio = a.audio
    if audio is None:
        cand = os.path.join(os.path.dirname(os.path.abspath(a.timeline)), "voice.mp3")
        if os.path.exists(cand):
            audio = cand
    info = render(shot, tl, a.out, voice_audio=audio, scale=a.scale,
                  fps=a.fps, tail=a.tail, crf=a.crf, voice_info=vinfo, sfx=a.sfx)
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
