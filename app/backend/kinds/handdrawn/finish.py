# -*- coding: utf-8 -*-
"""
Khâu hoàn thiện video (tuỳ chọn): intro, chuyển cảnh, outro, nhạc nền
=====================================================================
Gọi dự án Node trong app/finisher (HyperFrames + GSAP + ffmpeg) để biến các cảnh đã render
(data/projects/<id>/clips/shot-NN.mp4) thành video cuối "có dàn dựng":

  * intro  ~1,6 s: header + tên video được viết dần bằng bút chì, gạch chân vẽ tay
  * chuyển cảnh ~0,3 s: một mép giấy mềm quét qua, "lau" nét vẽ cũ (thay cho 0,3 s mờ cuối cảnh)
  * outro  ~2 s: lời mời theo dõi viết tay + mũi tên vẽ tay
  * nhạc nền (người dùng tự chọn tệp): tự hạ khi có giọng đọc, chuẩn hoá ~-14 LUFS

API:
    available() -> (bool, lý_do)
    ensure_installed(log=print)                 # chạy npm ci/npm install một lần
    finish(project_dir, clips, title, header, options, out_path, on_progress, cancel_event=None)

options = {"intro": bool, "outro": bool, "transitions": bool, "music": str|None, "outro_text": str,
           "sfx": bool}   # sfx: tiếng lướt khi chuyển cảnh, "pop" ở mở đầu / lời kết
(tuỳ chọn thêm: "transition_style": "wipe"|"fade"|"shader:<tên>", "html_fps": 30|60, "music_volume": 0.25)
"""
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

_APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # app/
FINISHER_DIR = os.environ.get("VIDEO_FINISHER_DIR", os.path.join(_APP, "finisher"))
FONTS_DIR = os.path.join(os.path.dirname(_APP), "skill", "assets", "fonts")
SKILL_SCRIPTS = os.path.join(os.path.dirname(_APP), "skill", "scripts")
ENTRY = os.path.join(FINISHER_DIR, "finish.mjs")
NODE_MIN_MAJOR = 22
# Gói bắt buộc phải có trong node_modules (tên -> đường dẫn package.json)
_REQUIRED = ("hyperframes", "gsap", "@hyperframes/shader-transitions")

_install_lock = threading.Lock()


class FinishError(RuntimeError):
    """Lỗi thân thiện (tiếng Việt) để hiện cho người dùng."""


class FinishCancelled(Exception):
    pass


# ----------------------------------------------------------------- môi trường
def _node():
    """Đường dẫn node (cho phép ghi đè bằng biến môi trường VIDEO_NODE)."""
    p = os.environ.get("VIDEO_NODE")
    if p and os.path.isfile(p):
        return p
    return shutil.which("node")


def _npm():
    p = os.environ.get("VIDEO_NPM")
    if p and os.path.isfile(p):
        return p
    return shutil.which("npm")  # trên Windows là npm.cmd — subprocess chạy được khi có đường dẫn đầy đủ


def _node_major(node):
    try:
        r = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=20,
                           **_no_window())
        m = re.match(r"v?(\d+)\.", (r.stdout or "").strip())
        return int(m.group(1)) if m else None
    except (OSError, subprocess.SubprocessError):
        return None


def _pinned():
    """Phiên bản đã ghim trong app/finisher/package.json."""
    with open(os.path.join(FINISHER_DIR, "package.json"), encoding="utf-8") as f:
        return json.load(f).get("dependencies", {})


def _deps_ok():
    """(True, "") nếu node_modules đã có đúng các gói ghim, ngược lại (False, lý do)."""
    try:
        pinned = _pinned()
    except (OSError, ValueError):
        return False, "Thiếu app/finisher/package.json."
    for name in _REQUIRED:
        pj = os.path.join(FINISHER_DIR, "node_modules", *name.split("/"), "package.json")
        try:
            with open(pj, encoding="utf-8") as f:
                ver = json.load(f).get("version")
        except (OSError, ValueError):
            return False, "Chưa cài thư viện cho khâu hoàn thiện (thiếu %s)." % name
        want = pinned.get(name)
        if want and ver != want:
            return False, "Thư viện %s đang là %s, cần %s — cần cài lại." % (name, ver, want)
    return True, ""


def available():
    """(True, "") nếu chạy được khâu hoàn thiện, ngược lại (False, lý do tiếng Việt)."""
    if not os.path.isfile(ENTRY):
        return False, "Thiếu thư mục app/finisher."
    node = _node()
    if not node:
        return False, "Chưa cài Node.js (cần bản %d trở lên) — tải tại nodejs.org." % NODE_MIN_MAJOR
    major = _node_major(node)
    if major is None:
        return False, "Không chạy được Node.js (%s)." % node
    if major < NODE_MIN_MAJOR:
        return False, "Node.js đang là v%d, cần v%d trở lên." % (major, NODE_MIN_MAJOR)
    try:
        from ffmpeg_util import ffmpeg_exe
        ffmpeg_exe()
    except ImportError:
        return False, "Thiếu imageio-ffmpeg (pip install imageio-ffmpeg)."
    return _deps_ok()


def ensure_installed(log=print):
    """Cài thư viện Node cho app/finisher nếu chưa có (chạy một lần, an toàn khi gọi lặp lại).

    Dùng `npm ci` khi có package-lock.json (đúng phiên bản đã khoá), không thì `npm install`.
    Không tải trình duyệt: khâu hoàn thiện dùng Chrome/Edge/Chromium có sẵn trên máy.
    """
    with _install_lock:
        ok, _ = _deps_ok()
        if ok:
            return
        node = _node()
        if not node or (_node_major(node) or 0) < NODE_MIN_MAJOR:
            raise FinishError("Cần Node.js v%d trở lên để dùng khâu hoàn thiện video." % NODE_MIN_MAJOR)
        npm = _npm()
        if not npm:
            raise FinishError("Không tìm thấy npm (thường đi kèm Node.js). Hãy cài lại Node.js.")
        has_lock = os.path.isfile(os.path.join(FINISHER_DIR, "package-lock.json"))
        cmd = [npm, "ci" if has_lock else "install", "--no-audit", "--no-fund", "--loglevel=error"]
        env = dict(os.environ, PUPPETEER_SKIP_DOWNLOAD="1", PUPPETEER_SKIP_CHROMIUM_DOWNLOAD="1",
                   npm_config_update_notifier="false")
        log("Đang cài thư viện cho khâu hoàn thiện (chỉ lần đầu, ~150 MB)…")
        t0 = time.time()
        try:
            r = subprocess.run(cmd, cwd=FINISHER_DIR, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=env, timeout=1800, **_no_window())
        except (OSError, subprocess.SubprocessError) as exc:
            raise FinishError("Cài thư viện thất bại: %s" % exc)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout or "").strip()[-600:]
            raise FinishError("Cài thư viện cho khâu hoàn thiện thất bại (kiểm tra mạng):\n%s" % tail)
        ok, why = _deps_ok()
        if not ok:
            raise FinishError(why)
        log("Đã cài xong thư viện (%.0f s)." % (time.time() - t0))


# ----------------------------------------------------------------- chạy
def _no_window():
    """Ẩn cửa sổ console của tiến trình con trên Windows."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def _kill_tree(proc):
    """Dừng node cùng mọi tiến trình con (Chrome, ffmpeg)."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           timeout=30, **_no_window())
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        try:
            proc.kill()
        except OSError:
            pass


def _layout(options):
    """Vị trí header / khối chữ khớp với cảnh đã render (skill/scripts/safe_area.py)."""
    if SKILL_SCRIPTS not in sys.path:
        sys.path.insert(0, SKILL_SCRIPTS)
    import safe_area
    lay = safe_area.FRAMES.get(options.get("frame") or safe_area.DEFAULT, safe_area.FULL)
    return {k: lay[k] for k in ("header_y", "card_l", "card_r")}


def finish(project_dir, clips, title, header, options, out_path, on_progress=None,
           cancel_event=None):
    """Dựng video hoàn thiện từ các cảnh đã render.

    clips: danh sách đường dẫn mp4 (hoặc dict {"path", "duration"}) theo thứ tự.
    on_progress(frac): gọi với tiến độ 0..1.
    cancel_event: threading.Event / multiprocessing Event; set() để huỷ (ném FinishCancelled).
    Trả về dict {"output", "seconds", "log"}. Lỗi: ném FinishError với thông điệp tiếng Việt.
    """
    ok, why = available()
    if not ok:
        raise FinishError(why)
    options = dict(options or {})
    music = options.get("music") or None
    if music and not os.path.isfile(music):
        raise FinishError("Không tìm thấy tệp nhạc nền: %s" % music)
    if not clips:
        raise FinishError("Chưa có cảnh nào đã render để hoàn thiện.")
    try:
        from ffmpeg_util import ffmpeg_exe
        ffmpeg = ffmpeg_exe()
    except Exception as exc:                                       # noqa: BLE001
        raise FinishError("Không tìm thấy ffmpeg (imageio-ffmpeg): %s" % exc)

    fin_dir = os.path.join(project_dir, "finish")
    os.makedirs(fin_dir, exist_ok=True)
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    job = {
        "clips": [{"path": os.path.abspath(c if isinstance(c, str) else c["path"])} for c in clips],
        "title": title or "",
        "header": header or "",
        "options": {
            "intro": bool(options.get("intro")),
            "outro": bool(options.get("outro")),
            "transitions": bool(options.get("transitions")),
            "music": os.path.abspath(music) if music else None,
            "outro_text": options.get("outro_text") or "Theo dõi để xem phần tiếp theo",
        },
        "layout": _layout(options),
        "output": out_path,
        "ffmpeg": ffmpeg,
        "fonts_dir": FONTS_DIR,
        "work_dir": os.path.join(fin_dir, "work"),
    }
    if options.get("sfx"):
        # mẫu âm thanh tổng hợp (vài trăm KB), ghi lại mỗi lần cho khớp phiên bản sfx.py
        if SKILL_SCRIPTS not in sys.path:
            sys.path.insert(0, SKILL_SCRIPTS)
        import sfx
        job["sfx"] = sfx.write_library(os.path.join(fin_dir, "sfx"))
    for k in ("transition_style", "html_fps", "music_volume", "loudness", "browser", "ffprobe",
              "workers", "keep_work"):
        if options.get(k) is not None:
            job[k] = options[k]
    job_path = os.path.join(fin_dir, "job.json")
    with open(job_path, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)

    popen_kw = dict(cwd=FINISHER_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, env=dict(os.environ, NO_COLOR="1", FORCE_COLOR="0"))
    if os.name == "nt":
        popen_kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        popen_kw["start_new_session"] = True     # để huỷ được cả nhóm tiến trình (Chrome, ffmpeg)
    t0 = time.time()
    proc = subprocess.Popen([_node(), ENTRY, job_path], **popen_kw)

    lines = queue.Queue()

    def reader():
        for raw in iter(proc.stdout.readline, b""):
            lines.put(raw.decode("utf-8", "replace").rstrip("\r\n"))
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    log_lines, error, output, done = [], None, None, False
    log_path = os.path.join(fin_dir, "finish.log")
    try:
        while not done:
            if cancel_event is not None and cancel_event.is_set():
                _kill_tree(proc)
                raise FinishCancelled()
            try:
                line = lines.get(timeout=0.25)
            except queue.Empty:
                continue
            if line is None:
                done = True
                break
            if line.startswith("PROGRESS "):
                if on_progress:
                    try:
                        on_progress(float(line[9:]))
                    except ValueError:
                        pass
                continue
            log_lines.append(line)
            if len(log_lines) > 4000:
                del log_lines[:1000]
            if line.startswith("ERROR "):
                error = line[6:].strip()
            elif line.startswith("OUTPUT "):
                output = line[7:].strip()
        proc.wait()
    finally:
        if proc.poll() is None:
            _kill_tree(proc)
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines))
        except OSError:
            pass
    if proc.returncode != 0 or not output:
        raise FinishError(error or "Khâu hoàn thiện video thất bại (mã %s). Xem %s"
                          % (proc.returncode, log_path))
    if on_progress:
        on_progress(1.0)
    return {"output": output, "seconds": time.time() - t0, "log": log_path}


if __name__ == "__main__":
    # Thử nhanh: python finish.py <project_dir> [nhạc.mp3]
    pd = sys.argv[1]
    with open(os.path.join(pd, "project.json"), encoding="utf-8") as f:
        p = json.load(f)
    clip_dir = os.path.join(pd, "clips")
    cl = [os.path.join(clip_dir, n) for n in sorted(os.listdir(clip_dir)) if n.endswith(".mp4")]
    print(available())
    ensure_installed()
    res = finish(pd, cl, p.get("title", ""), p.get("settings", {}).get("header", ""),
                 {"intro": True, "outro": True, "transitions": True,
                  "music": sys.argv[2] if len(sys.argv) > 2 else None},
                 os.path.join(pd, "out", "video-finished.mp4"),
                 lambda x: print("\r%5.1f%%" % (x * 100), end="", flush=True))
    print("\n", res)
