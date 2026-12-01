# -*- coding: utf-8 -*-
"""
Hiệu ứng âm thanh của cảnh
==========================
Hai nguồn:
  * Thư viện tiếng (assets/sfx/catalog.json; tệp <id>.mp3 KHÔNG nằm trong repo vì bản quyền không rõ:
    app tự tải từ nguồn ghi trong catalog (myinstants.com) qua sfx_fetch.py lần đầu cần tới, chuẩn hoá cùng
    độ to rồi lưu vào assets/sfx/; tải hết một lượt: python sfx.py --fetch). Phần tử nào có "sfx": "<id>" thì tiếng đó vang lúc phần tử bắt đầu vẽ
    ("sfx_at": "end" = lúc vẽ xong), nằm dưới lời đọc và tắt mờ ở cuối cảnh (bed()); câu meme có lời vang
    sau lời đọc. Dự án có thể có tiếng riêng (id "my_...") trong thư mục riêng.
  * Tiếng "pop" tổng hợp bằng code cho khâu hoàn thiện (tiêu đề mở đầu, mũi tên lời kết).
Không có tiếng tự động: cảnh nào không gắn tiếng thì im, để tiếng chỉ vang ở khoảnh khắc đáng nhấn.

shot_track(...) dựng một rãnh mono SR Hz cho cả cảnh để animate.mix_sfx trộn với giọng đọc.

Dùng thử:  python sfx.py <thư_mục>   -> ghi pop.wav
           python sfx.py --fetch      -> tải các tiếng thư viện còn thiếu
"""
import json
import os
import subprocess
import sys
import threading
import wave

import numpy as np

SR = 48000
LIB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sfx")
CUSTOM_PREFIX = "my_"      # tiếng riêng của dự án
# Thư viện đã chuẩn hoá về RMS -18 dBFS (ngang giọng đọc): hạ xuống để nằm dưới lời
GAIN = 0.6                 # tiếng hiệu ứng thường (cả tiếng riêng của dự án)
GAIN_VOICE = 0.75          # câu meme có lời (nhóm "vn") phải nghe rõ chữ
AFTER_GAP = 0.08           # câu meme có lời vang sau lời đọc của cảnh, cách một nhịp ngắn
PUNCH_MAX = 2.5            # câu meme vang tối đa chừng này giây (nhiều file cười / nhạc kéo 5–10 s, làm cảnh lê thê)
PUNCH_FADE = 0.4           # mờ dần ở đuôi khi bị cắt bớt


def pop(duration=0.12):
    """Tiếng "bóp" tròn: sin trượt cao độ 640 -> 300 Hz kèm bồi âm nhẹ, tắt nhanh."""
    n = int(duration * SR)
    t = np.arange(n) / SR
    f = 300 + 340 * np.exp(-t / 0.022)
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = (1 - np.exp(-t / 0.0025)) * np.exp(-t / 0.032)
    return ((np.sin(ph) + 0.18 * np.sin(2 * ph)) * env * 0.2).astype(np.float32)


# ----------------------------------------------------------------- thư viện tiếng
_catalog = None
_cache = {}


def catalog():
    """{id: mục trong catalog.json} của bộ tiếng có sẵn."""
    global _catalog
    if _catalog is None:
        try:
            with open(os.path.join(LIB_DIR, "catalog.json"), encoding="utf-8") as f:
                _catalog = {it["id"]: it for it in json.load(f)["items"]}
        except (OSError, ValueError, KeyError):
            _catalog = {}
    return _catalog


PROMPT_GROUPS = {"ve": "paper and pencil", "chuyen": "transitions", "nhan": "emphasis", "tien": "money",
                 "cam": "emotion", "hai": "slapstick", "doi": "everyday", "vn": "Vietnamese spoken meme"}


def prompt_list(skip_groups=()):
    """Danh sách tiếng cho prompt của Claude: một dòng mỗi nhóm, "`id` (nhãn: khi nào dùng)"."""
    lines = []
    for g, title in PROMPT_GROUPS.items():
        if g in skip_groups:
            continue
        items = [it for it in catalog().values() if it.get("group") == g and not it["id"].startswith("pencil")]
        if items:
            lines.append("- %s: %s" % (title, "; ".join(
                "`%s` (%s: %s)" % (it["id"], it["label"], it["hint"]) for it in items)))
    return "\n".join(lines)


def valid_id(sid):
    return bool(sid) and len(sid) <= 64 and all(c.isalnum() or c in "_-" for c in sid)


def resolve(sid, dirs=()):
    """Đường dẫn tệp của tiếng sid: thư mục riêng của dự án trước, rồi thư viện chung (chưa có thì tải về)."""
    if not valid_id(sid):
        return None
    for d in list(dirs) + [LIB_DIR]:
        p = os.path.join(d, sid + ".mp3")
        if os.path.isfile(p):
            return p
    return fetch(sid)


_fetch_lock = threading.Lock()
_fetch_failed = set()      # tiếng tải lỗi trong lần chạy này: không thử lại liên tục


def fetch(sid):
    """Tải một tiếng của thư viện từ nguồn trong catalog.json, chuẩn hoá rồi lưu assets/sfx/<id>.mp3.
    Trả về đường dẫn, hoặc None khi không có trong catalog / không tải được (cảnh vẫn dựng, chỉ thiếu tiếng)."""
    it = catalog().get(sid)
    if not it or not it.get("source") or sid in _fetch_failed:
        return None
    dst = os.path.join(LIB_DIR, sid + ".mp3")
    with _fetch_lock:
        if os.path.isfile(dst):
            return dst
        try:
            import sfx_fetch
            tmp = dst + ".part.mp3"
            sfx_fetch.download(it["source"], tmp)
            os.replace(tmp, dst)
            return dst
        except Exception as exc:  # mạng / nguồn đã gỡ tiếng
            _fetch_failed.add(sid)
            print("Không tải được tiếng %s: %s" % (sid, exc), file=sys.stderr)
            return None


def missing():
    """id các tiếng thư viện chưa có tệp trên máy."""
    return [sid for sid in catalog() if not os.path.isfile(os.path.join(LIB_DIR, sid + ".mp3"))]


def fetch_all(on_item=None):
    """Tải các tiếng còn thiếu (lần đầu mở app chạy nền). Trả về số tiếng tải được."""
    got = 0
    for sid in missing():
        ok = fetch(sid) is not None
        got += ok
        if on_item:
            on_item(sid, ok)
    return got


def load(path):
    """Giải mã thành mảng float32 mono SR Hz (cache theo đường dẫn + thời điểm sửa)."""
    key = (path, os.path.getmtime(path))
    if key not in _cache:
        import imageio_ffmpeg
        r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", path, "-vn",
                            "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if r.returncode != 0:
            raise RuntimeError("Không đọc được tiếng %s: %s" % (path, r.stderr.decode("utf-8", "ignore")[-300:]))
        _cache[key] = np.frombuffer(r.stdout, np.float32).copy()
    return _cache[key]


def _gain(sid):
    it = catalog().get(sid) or {}
    return GAIN_VOICE if it.get("group") == "vn" else GAIN


def _add(out, clip, at):
    s = int(round(at * SR))
    if s >= len(out) or len(clip) == 0:
        return
    if s < 0:
        clip, s = clip[-s:], 0
    e = min(len(out), s + len(clip))
    seg = clip[: e - s]
    if e - s < len(clip):                       # bị cắt ở cuối cảnh: mờ 80 ms cho khỏi nghe cụt
        k = min(len(seg), int(0.08 * SR))
        seg = seg.copy()
        seg[len(seg) - k:] *= np.linspace(1.0, 0.0, k, dtype=np.float32)
    out[s:e] += seg


def spoken(sid):
    """Tiếng có lời (câu meme): phát sau lời đọc để không đè lên giọng."""
    return (catalog().get(sid) or {}).get("group") == "vn"


def when(el):
    """"start" (lúc bắt đầu vẽ) | "end" (lúc vẽ xong) | "after" (sau lời đọc của cảnh)."""
    at = el.get("sfx_at")
    if at in ("start", "end", "after"):
        return at
    return "after" if spoken(el.get("sfx", "")) else "start"


def element_events(elements, timeline):
    """[(thời điểm, id, âm lượng)] của các phần tử có "sfx"."""
    ev = []
    for it in timeline.get("items", []):
        i = it["i"]
        el = elements[i] if i < len(elements) else {}
        sid = el.get("sfx")
        if not sid:
            continue
        w = when(el)
        if w == "after":
            at = float(timeline.get("total", 0)) + AFTER_GAP
        else:
            at = float(it["start"]) + (float(it.get("dur", 0)) if w == "end" else 0.0)
        ev.append((at, sid, float(el.get("sfx_volume", 1.0))))
    return ev


def speech_frames(voice_path, hop=0.01, floor_db=-42.0):
    """Mảng bool theo từng 10 ms: True = đang có lời đọc."""
    x = load(voice_path)
    k = int(SR * hop)
    n = len(x) // k
    if n == 0:
        return np.zeros(0, bool)
    rms = np.sqrt((x[: n * k].reshape(n, k) ** 2).mean(axis=1))
    return rms > 10 ** (floor_db / 20.0)


# Trộn kiểu "tiếng nền của khoảnh khắc": tiếng vang đúng lúc hình xuất
# hiện, nằm DƯỚI lời đọc chứ không ngắt lời, tự lùi khi có lời và tắt mờ khi sang cảnh / câu sau.
UNDER_VOICE_DB = -10.0     # mức tiếng so với giọng khi đang có lời
IN_GAP_DB = -4.0           # mức tiếng trong quãng nghỉ giữa các cụm lời
FADE = 0.12                # mờ dần trước khi bị cắt
SPILL = 1.0                # tiếng còn vang thì lấn sang câu sau tối đa chừng này giây, mờ dần, vẫn nằm dưới lời
SPILL_BUSY = 0.25          # ... nhưng chỉ chừng này nếu câu sau có tiếng riêng (không đè hai tiếng lên nhau)


def level_db(x, floor_db=-45.0):
    """Mức RMS (dB) của phần có tiếng trong mẫu (bỏ qua đoạn lặng)."""
    k = int(SR * 0.02)
    n = len(x) // k
    if not n:
        return -90.0
    r = np.sqrt((x[: n * k].reshape(n, k) ** 2).mean(axis=1))
    r = r[r > 10 ** (floor_db / 20.0)]
    return float(20 * np.log10(np.sqrt((r ** 2).mean()))) if len(r) else -90.0


def duck_env(voice, total_n, hop=0.01):
    """0..1 cho từng mẫu: 1 = đang có lời (bắt nhanh 30 ms, nhả chậm 250 ms)."""
    k = int(SR * hop)
    n = len(voice) // k
    sp = np.zeros(int(np.ceil(total_n / float(k))) + 1, np.float32)
    if n:
        rms = np.sqrt((voice[: n * k].reshape(n, k) ** 2).mean(axis=1))
        sp[:n] = (rms > 10 ** (-40 / 20.0)).astype(np.float32)
    env, e = np.zeros_like(sp), 0.0
    up, down = 1 - np.exp(-hop / 0.03), 1 - np.exp(-hop / 0.25)
    for i, v in enumerate(sp):
        e += (v - e) * (up if v > e else down)
        env[i] = e
    return np.repeat(env, k)[:total_n]


def audible(clip, floor_db=-40.0):
    """Clip bỏ khoảng lặng cuối file (dưới đỉnh floor_db): nhiều tiếng meme có lời chỉ nói 2 s rồi im thêm 2 s."""
    k = int(SR * 0.01)
    n = len(clip) // k
    if n == 0:
        return clip
    rms = np.sqrt((clip[: n * k].reshape(n, k) ** 2).mean(axis=1))
    on = np.where(rms > rms.max() * 10 ** (floor_db / 20.0))[0]
    if not len(on):
        return clip
    return clip[: min(len(clip), (on[-1] + 1) * k + int(0.05 * SR))]


def punch(clip, sid=""):
    """Câu meme có lời đã gọt: bỏ khoảng lặng cuối, giữ tối đa PUNCH_MAX giây (hoặc "keep" trong catalog), mờ đuôi."""
    clip = audible(clip)
    keep = float((catalog().get(sid) or {}).get("keep") or PUNCH_MAX)
    m = int(keep * SR)
    if len(clip) <= m:
        return clip
    c = clip[:m].copy()
    f = min(m, int(PUNCH_FADE * SR))
    c[-f:] *= np.linspace(1.0, 0.0, f, dtype=np.float32) ** 2
    return c


def bed(out, clip, at, until, voice_db, env, spill=0.0):
    """Cộng tiếng clip vào out từ giây at, nằm dưới lời (theo env, mức so với voice_db). Tới giây until (mốc cắt
    cảnh) thì tắt: spill = 0 cắt + mờ FADE; spill > 0 cho tiếng còn vang lấn thêm tối đa spill giây, mờ dần suốt đoạn
    lấn (tiếng kết câu ở câu ngắn không bị chặt cụt)."""
    clip = audible(clip)
    hard = max(0, int((until - at) * SR))
    m = min(len(clip), hard + int(max(0.0, spill) * SR))
    if m <= 0:
        return
    c = clip[:m].copy()
    if m > hard and spill > 0:                  # đoạn lấn: mờ từ mốc cắt về 0 (đường cong mượt)
        t = np.linspace(0.0, 1.0, m - hard, dtype=np.float32)
        c[hard:] *= (1.0 - t) ** 2 if m < len(clip) else (1.0 - t * 0.6) ** 2
    else:
        f = min(m, int(FADE * SR))
        if f and m < len(clip):
            c[-f:] *= np.linspace(1.0, 0.0, f, dtype=np.float32)
    s0 = int(at * SR)
    e = env[s0:s0 + len(c)]
    if len(e) < len(c):
        e = np.concatenate([e, np.zeros(len(c) - len(e), np.float32)])
    g = 10 ** ((voice_db - level_db(clip) + IN_GAP_DB + (UNDER_VOICE_DB - IN_GAP_DB) * e) / 20.0)
    _add(out, (c * g).astype(np.float32), at)


def punchline(out, clip, at, voice_db):
    """Câu meme có lời: vang trọn trong khoảng lặng riêng, ngang giọng đọc để nghe rõ chữ."""
    _add(out, clip * 10 ** ((voice_db - 1.0 - level_db(clip)) / 20.0), at)


def after_tail(elements, dirs=()):
    """Số giây cần giữ cảnh sau lời đọc để câu meme "after" vang trọn (0 nếu không có)."""
    need = 0.0
    for el in elements:
        if el.get("sfx") and when(el) == "after":
            path = resolve(el["sfx"], dirs)
            if path:
                need = max(need, AFTER_GAP + len(punch(load(path), el["sfx"])) / float(SR) + 0.2)
    return need


def shot_track(elements, timeline, duration, volume=1.0, dirs=(), voice=None):
    """Rãnh hiệu ứng cả cảnh: mỗi tiếng vang lúc phần tử bắt đầu vẽ (hoặc vẽ xong), nằm dưới lời đọc của cảnh
    (voice: tệp giọng) và tắt mờ ở cuối cảnh; câu meme "after" vang sau lời. Trả về None khi cảnh không có tiếng."""
    n = int(round(duration * SR))
    out = np.zeros(max(n, 0), np.float32)
    if volume <= 0:
        return None
    ev = []
    for at, sid, vol in element_events(elements, timeline):
        path = resolve(sid, dirs)
        if path:
            ev.append((at, sid, vol, punch(load(path), sid) if at >= float(timeline.get("total", 0)) else load(path)))
    if not ev:
        return None
    v = load(voice) if voice and os.path.isfile(voice) else np.zeros(0, np.float32)
    v_db = level_db(v) if len(v) else -20.0
    env = duck_env(v, n)
    talk_end = float(timeline.get("total", 0))
    for at, sid, vol, clip in ev:
        clip = clip * (vol * volume)
        if at >= talk_end:                          # vang sau lời đọc (câu meme / "after")
            punchline(out, clip, at, v_db)
        else:
            bed(out, clip, at, duration, v_db, env)
    return out


def write_wav(path, samples):
    """Ghi WAV 16 bit mono SR Hz."""
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def write_library(out_dir):
    """Ghi các mẫu cho khâu hoàn thiện, trả về {tên: đường dẫn}."""
    lib = {"pop": pop()}
    return {k: write_wav(os.path.join(out_dir, k + ".wav"), v) for k, v in lib.items()}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fetch"]:
        need = missing()
        print("Cần tải %d tiếng" % len(need))
        n = fetch_all(lambda sid, ok: print(("  ok   " if ok else "  lỗi ") + sid))
        print("Đã tải %d/%d" % (n, len(need)))
    else:
        print(write_library(sys.argv[1] if len(sys.argv) > 1 else "."))
