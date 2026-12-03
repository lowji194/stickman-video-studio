# -*- coding: utf-8 -*-
"""
Cầu nối tới engine vẽ trong skill/scripts
========================================
Mọi thứ app cần từ engine: dựng spec của cảnh, ảnh phác (thumbnail), giọng đọc,
timeline, render từng cảnh (chạy trong process riêng, báo tiến độ qua queue) và ghép.
"""
import json
import os
import random
import subprocess
import time
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))                  # app/backend/kinds/handdrawn
_BACKEND = os.path.dirname(os.path.dirname(_HERE))                 # app/backend
REPO = os.path.dirname(os.path.dirname(_BACKEND))
SKILL_SCRIPTS = os.environ.get("VIDEO_SKILL_SCRIPTS", os.path.join(REPO, "skill", "scripts"))
if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)

if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import animate  # noqa: E402
import safe_area  # noqa: E402
import sfx  # noqa: E402
import timeline as tl_mod  # noqa: E402
import tts  # noqa: E402
from core import clips as clip_cache  # noqa: E402

VOICES = {"vi-VN-NamMinhNeural": "Nam Minh (nam)", "vi-VN-HoaiMyNeural": "Hoài My (nữ)"}
OWN_PROVIDER = "own"          # settings["tts"]["provider"] của dự án nhập SRT + bản thu
OWN_VOICE = "own-recording"   # chữ ký "voice" trong voice.json do importer ghi
PREVIEW_EVERY = 12          # khung: bao lâu ghi lại một ảnh xem trước khi render
SHOT_TAIL = 0.3             # giây sau lời đọc: vừa đủ cho 0,3 s mờ về giấy, không để thời gian chết
END_TAIL = 1.0              # cảnh cuối: giữ hình thêm một nhịp để video không dừng ngay sau chữ cuối


class Cancelled(Exception):
    pass


def shot_spec(project, i):
    """Spec đầy đủ của cảnh i cho engine (thêm cài đặt chung của dự án)."""
    s = project["storyboard"]["shots"][i]
    st = project["settings"]
    spec = {
        "title": "shot-%02d" % (i + 1), "theme": "vi",
        "fps": st.get("fps", 60), "seed": 7 + i * 4, "header": st.get("header", ""),
        "voice": st.get("voice", "vi-VN-NamMinhNeural"),
        "voice_text": s["voice_text"], "keywords": s.get("keywords", []),
        "captions": s.get("captions") or [],
        "emotion": s.get("emotion") or "",            # thẻ cảm xúc cho giọng ElevenLabs
        "elements": s["elements"],
    }
    if st.get("brand") and st.get("watermark"):
        import brands
        spec["watermark"] = brands.watermark_path(st["brand"])
    # hiệu ứng âm thanh gắn theo phần tử (tab Dự án -> Hoàn thiện); dự án cũ mặc định bật
    spec["sfx"] = 1.0 if (st.get("finish") or {}).get("sfx", True) else 0.0
    # khung xuất (4:5 mặc định / 9:16): toạ độ kịch bản giữ khung gốc, engine thu hình vào khung (safe_area.py)
    spec["frame"] = safe_area.frame_id(st)
    spec["size"] = list(safe_area.FRAMES[spec["frame"]]["size"])
    if st.get("tts"):        # {"provider", "voice", "speed"} — thiếu thì synth_voice dùng Edge như cũ
        spec["tts"] = dict(st["tts"])
    return spec


COVER_TITLE_FONT = os.path.join(os.path.dirname(SKILL_SCRIPTS), "assets", "fonts", "Itim-Regular.ttf")


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and draw.textlength(t, font=font) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def _balanced(draw, text, font, max_w):
    """Ít dòng nhất trong max_w, rồi thu hẹp dần để các dòng dài gần bằng nhau (không để chữ mồ côi)."""
    lines = _wrap(draw, text, font, max_w)
    w = max_w
    while w > 200:
        trial = _wrap(draw, text, font, w - 20)
        if len(trial) > len(lines):
            break
        lines, w = trial, w - 20
    return lines


def _content_box(elems):
    """Khung bao (toạ độ khung gốc) của các phần tử đã dựng: nét vẽ + chữ."""
    xs, ys = [], []
    for el in elems:
        for st in el.strokes:
            for x, y in st.pts:
                xs.append(x)
                ys.append(y)
        for tr in el.texts:
            w = len(tr.text) * tr.size * 0.5
            x0 = tr.x - w / 2 if tr.align == "center" else tr.x
            xs += [x0, x0 + w]
            ys += [tr.y, tr.y + tr.size * 1.2]
    if not xs:
        return 40.0, 130.0, 1040.0, 1395.0
    return min(xs), min(ys), max(xs), max(ys)


def cover(spec, title, out_path, scale=2.0):
    """Ảnh bìa 1080×1920 (TikTok / Reels / Shorts): tên series, tên video viết tay cỡ lớn, bên dưới là
    hình của cảnh mở đầu đã vẽ xong. Nội dung chính nằm trong dải giữa 3:4 mà lưới trang cá nhân giữ lại."""
    from PIL import ImageDraw, ImageFont
    spec = dict(spec, frame="cover", size=[1080, 1920])
    theme, fonts, elems = animate.build_shot(spec)
    # hình cảnh mở đầu phóng theo đúng khung bao của nó, lấp dải x 110–970, y 820–1660
    x0, y0, x1, y1 = _content_box(elems)
    pad = 30
    k = min(860.0 / (x1 - x0 + 2 * pad), 840.0 / (y1 - y0 + 2 * pad), 1.15)
    lay = dict(safe_area.FRAMES["cover"], k=k,
               ox=540 - (x0 + x1) / 2.0 * k, oy=1240 - (y0 + y1) / 2.0 * k)
    spec["layout"] = lay
    done = {"total": 1.0, "items": [{"i": i, "start": 0.0, "dur": 0.01} for i in range(len(elems))]}
    img = animate.compose_frame(spec, done, theme, fonts, elems, [], 999.0, scale).convert("RGB")
    title = " ".join((title or "").split())
    if title:
        d = ImageDraw.Draw(img)
        for size in range(132, 70, -6):          # chữ to nhất mà vẫn gói trong 3 dòng
            font = ImageFont.truetype(COVER_TITLE_FONT, size)
            lines = _balanced(d, title, font, 900)
            if len(lines) <= 3:
                break
        lh = size * 1.12
        top = 300 + (480 - lh * len(lines)) / 2.0   # khối chữ căn giữa dải y 300–780
        for n, line in enumerate(lines):
            w = d.textlength(line, font=font)
            d.text(((1080 - w) / 2.0, top + n * lh), line, font=font, fill=theme["ink"])
        # gạch chân nét bút màu nhấn dưới dòng cuối
        w = d.textlength(lines[-1], font=font)
        y = top + len(lines) * lh + 6
        d.line([((1080 - w) / 2.0 + 8, y), ((1080 + w) / 2.0 - 8, y + 5)], fill=theme["accent"], width=7)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp.jpg"
    img.save(tmp, quality=90)
    os.replace(tmp, out_path)
    return out_path


def embed_cover(mp4, jpg):
    """Gắn ảnh bìa vào mp4 (attached picture): trình xem file và một số app hiện ảnh này làm hình đại diện."""
    from ffmpeg_util import ffmpeg_exe
    tmp = os.path.splitext(mp4)[0] + ".cover.mp4"
    r = subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-i", mp4, "-i", jpg,
                        "-map", "0", "-map", "1", "-c", "copy", "-disposition:v:1", "attached_pic",
                        "-movflags", "+faststart", tmp], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if r.returncode != 0:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    os.replace(tmp, mp4)
    return True


def thumbnail(spec, out_path, scale=0.5):
    """Ảnh khung cuối của cảnh (mọi phần tử đã vẽ xong) — dùng làm ảnh phác trên thẻ cảnh."""
    theme, fonts, elems = animate.build_shot(spec)
    done = {"total": 1.0, "items": [{"i": i, "start": 0.0, "dur": 0.01} for i in range(len(elems))]}
    # vẽ siêu mẫu 2x như khi render video (PIL không khử răng cưa nét), compose_frame thu về khung gốc
    from PIL import Image
    img = animate.compose_frame(spec, done, theme, fonts, elems, [], 999.0, 2.0)
    img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.convert("RGB").save(out_path, quality=85)


def tts_choice(spec, rate=None):
    """(nhà cung cấp, giọng, tốc độ) của cảnh. Spec cũ không có "tts": Edge, spec["voice"], -4% ≈ 0.96."""
    t = spec.get("tts")
    if t:
        return (t.get("provider") or tts.DEFAULT_PROVIDER, t.get("voice") or None,
                float(t.get("speed") or 1.0))
    speed = 0.96
    if rate:
        try:
            speed = 1.0 + float(str(rate).strip().rstrip("%")) / 100.0
        except ValueError:
            pass
    return "edge", spec.get("voice") or "vi-VN-NamMinhNeural", speed


def synth_voice(spec, out_dir, rate=None, tts_cfg=None):
    """Đọc lời của cảnh bằng nhà cung cấp đã chọn -> out_dir/voice.mp3 + voice.json.

    tts_cfg: cài đặt (key, vùng, model...) của nhà cung cấp đó; Edge không cần.
    """
    provider, voice, speed = tts_choice(spec, rate)
    if provider == OWN_PROVIDER:
        # giọng người dùng tự thu (nhập SRT + audio): không bao giờ đọc lại bằng TTS
        raise tts.TTSError("Cảnh này dùng giọng tự thu nhưng không tìm thấy %s (hoặc file hỏng). "
                           "Hãy nhập lại phụ đề và file thu âm."
                           % os.path.join(out_dir, "voice.json"))
    return tts.synthesize(provider, tts_cfg or {}, spec["voice_text"], out_dir, voice, speed,
                          tone=spec.get("emotion", ""))


def _save_preview(img, path):
    """Ảnh xem trước chỉ để xem tiến độ: ghi hỏng (Windows khoá file khi trình duyệt đang đọc) thì bỏ qua,
    không bao giờ làm hỏng cảnh."""
    tmp = path + ".tmp.jpg"
    try:
        img.save(tmp, quality=80)
        for _ in range(3):
            try:
                os.replace(tmp, path)
                return True
            except PermissionError:
                time.sleep(0.05)
    except OSError:
        pass
    return False


def render_shot_worker(job, queue, cancel):
    """Chạy trong process con: giọng đọc (nếu thiếu) -> timeline -> render mp4.

    job: {index, spec, audio_dir, out_mp4, preview_jpg, scale, rate?, tts_cfg?, tail?, code?}
    queue nhận các sự kiện {"shot", "kind": voice|frames|preview|done|error, ...}. Clip đã dựng với cùng lời,
    giọng, hình, cỡ và mã engine (core/clips.signature) thì dùng lại, báo "done" với reused=True.
    """
    i = job["index"]
    try:
        spec = job["spec"]
        vjson = os.path.join(job["audio_dir"], "voice.json")
        cfg = job.get("tts_cfg") or {}
        if not _voice_matches(vjson, spec, cfg, job.get("rate")):
            queue.put({"shot": i, "kind": "voice"})
            synth_voice(spec, job["audio_dir"], job.get("rate"), cfg)
        with open(vjson, encoding="utf-8") as f:
            vinfo = json.load(f)
        tl = tl_mod.build_timeline(spec, vinfo)

        def on_frame(fi, n, img):
            if cancel.is_set():
                raise Cancelled()
            if fi % 15 == 0 or fi == n - 1:
                queue.put({"shot": i, "kind": "frames", "frame": fi + 1, "total": n})
            if (fi % PREVIEW_EVERY == 0 or fi == n - 1) and _save_preview(img.resize((270, max(1, round(270 * img.height / img.width)))),
                                                                          job["preview_jpg"]):
                queue.put({"shot": i, "kind": "preview", "frame": fi + 1})

        # dùng file cạnh voice.json thay vì đường dẫn tuyệt đối lưu bên trong: dự án chép
        # sang máy / hệ điều hành khác vẫn render được
        tail = job.get("tail", SHOT_TAIL)
        dirs = spec.get("sfx_dirs") or ()
        if spec.get("sfx", 0.0) > 0:          # câu meme vang sau lời đọc: giữ cảnh tới khi dứt câu
            tail = max(tail, sfx.after_tail(spec["elements"], dirs))
        sig = clip_cache.signature(spec, vinfo, job["scale"], tail, job.get("code"))
        if clip_cache.fresh(job["out_mp4"], sig):
            queue.put({"shot": i, "kind": "done", "duration": tl["total"] + tail, "reused": True})
            return
        clip_cache.unmark(job["out_mp4"])
        animate.render(spec, tl, job["out_mp4"], voice_audio=os.path.join(job["audio_dir"], "voice.mp3"),
                       scale=job["scale"],
                       fps=spec["fps"], tail=tail, voice_info=vinfo, log=lambda *a: None,
                       on_frame=on_frame, sfx=spec.get("sfx", 0.0), sfx_dirs=dirs)
        clip_cache.mark(job["out_mp4"], sig)
        queue.put({"shot": i, "kind": "done", "duration": tl["total"] + tail})
    except Cancelled:
        queue.put({"shot": i, "kind": "cancelled"})
    except Exception as exc:                                   # noqa: BLE001
        queue.put({"shot": i, "kind": "error", "message": "%s: %s" % (type(exc).__name__, exc)})


def _voice_matches(vjson, spec, tts_cfg=None, rate=None):
    """Giọng đã có và đúng lời + đúng chữ ký giọng (nhà cung cấp:giọng:model:tốc độ) thì không đọc lại."""
    if not os.path.exists(vjson):
        return False
    try:
        with open(vjson, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return False
    provider, voice, speed = tts_choice(spec, rate)
    if provider == OWN_PROVIDER:
        # bản thu cố định: lời có sửa thì phụ đề/cue vẫn theo voice.json gốc, không đọc lại
        return v.get("voice") == OWN_VOICE and os.path.exists(
            os.path.join(os.path.dirname(vjson), "voice.mp3"))
    if v.get("text") != spec["voice_text"]:
        return False
    try:
        sig = tts.signature(provider, tts_cfg or {}, voice, speed)
    except tts.TTSError:
        return False
    if tts.is_current(v, spec["voice_text"], sig, tts_cfg, spec.get("emotion", "")):
        return True
    # voice.json cũ (trước khi có nhiều nhà cung cấp) lưu tên giọng Edge trần + rate -4%
    return ("tts" not in spec and v.get("voice") == spec.get("voice")
            and v.get("rate", "-4%") == (rate or "-4%"))


def join(clips, out_mp4):
    """Ghép các cảnh đã render thành video cuối (không phụ đề ASS: phụ đề đã vẽ trong khung)."""
    r = subprocess.run([sys.executable, os.path.join(SKILL_SCRIPTS, "join.py"), "-o", out_mp4,
                        "--clip"] + clips + ["--no-subs"],
                       capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    if r.returncode != 0:
        raise RuntimeError("Ghép video thất bại: %s" % (r.stderr or r.stdout)[-600:])
