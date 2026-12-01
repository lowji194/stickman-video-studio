# -*- coding: utf-8 -*-
"""
Nhập phụ đề SRT (+ bản thu giọng của người dùng)
===============================================
Người dùng tự thu giọng (hoặc đã có phụ đề) muốn app vẽ theo ĐÚNG giọng của họ:

  parse_srt(text)            -> [{"start", "end", "text"}]   (giây, float)
  group_cues(cues, ...)      -> [[cue, ...], ...]             gom phụ đề thành cảnh ở ranh giới câu
  import_project(srt, audio, project_dir, on_stage)
                             -> {"shots_text", "audio_mode", "scenes", ...}

Khi có file âm thanh, mỗi cảnh được cắt ra audio/shot-NN/voice.mp3 và ghi voice.json đúng
hợp đồng của renderer ({"audio","duration","text","voice","words","subs"}), với
"voice": "own-recording". Dự án phải đặt settings["tts"] = {"provider": "own"} để engine
không bao giờ đọc lại bằng TTS (xem engine._voice_matches / engine.synth_voice).

parse_srt chuyển từ scripts/parse_srt.py của dự án srt-whiteboard-animation
(https://github.com/geeklee/srt-whiteboard-animation, giấy phép MIT).
"""
import json
import os
import re
import subprocess
import sys

_BACKEND = os.path.dirname(os.path.abspath(__file__))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from tts import common  # noqa: E402

OWN_VOICE = "own-recording"        # chữ ký giọng trong voice.json của bản thu người dùng
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".webm", ".mp4")
PAD = 0.25                          # giây đệm trước/sau mỗi cảnh khi cắt (không lấn sang cảnh bên)

_TIME = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})")
_SENT_END = re.compile(r"[.!?…。！？]['\"”’)\]»]*$")


class ImportFailed(RuntimeError):
    """Lỗi nhập phụ đề / âm thanh, thông điệp tiếng Việt hiển thị thẳng cho người dùng."""


# ----------------------------------------------------------------- phụ đề
def _to_sec(h, m, s, ms):
    return (int(h) * 60 + int(m)) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000.0


def parse_srt(text):
    """Đọc SRT -> [{"start", "end", "text"}] (giây). Chịu được BOM, CRLF, dòng trống thừa,
    phần nghìn giây ngăn bằng ',' hoặc '.', thẻ <i>/<b>/{\\an8} trong lời."""
    text = (text or "").lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        k = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if k is None:
            continue
        times = _TIME.findall(lines[k])
        if len(times) < 2:
            continue
        start, end = _to_sec(*times[0]), _to_sec(*times[1])
        body = " ".join(lines[k + 1:])
        body = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", body)           # bỏ thẻ định dạng
        body = re.sub(r"\s+", " ", body).strip()
        if not body or end <= start:
            continue
        cues.append({"start": round(start, 3), "end": round(end, 3), "text": body})
    cues.sort(key=lambda c: c["start"])
    return cues


def _sentence_end(text):
    return bool(_SENT_END.search(text.strip()))


def group_cues(cues, target=5.5, min_s=3.0, max_s=9.0):
    """Gom các phụ đề liền nhau thành cảnh, ưu tiên cắt ở cuối câu.

    Quy hoạch động trên mọi cách cắt: mỗi cảnh tốn ((dài - target)/target)^2, cộng phạt nếu
    không kết thúc ở cuối câu, ngắn hơn min_s; cảnh dài hơn max_s bị cấm (trừ khi chỉ có một
    phụ đề dài sẵn). Trả về [[cue, ...], ...] theo thứ tự.
    """
    n = len(cues)
    if not n:
        return []
    inf = float("inf")

    def cost(i, j):                       # cảnh gồm cues[i..j]
        span = cues[j]["end"] - cues[i]["start"]
        if span > max_s and j > i:
            return inf
        c = ((span - target) / target) ** 2
        if span < min_s:
            c += 1.0 + 3.0 * (min_s - span) / min_s
        if j < n - 1 and not _sentence_end(cues[j]["text"]):
            c += 1.5
        return c

    best = [0.0] + [inf] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            if cues[j - 1]["end"] - cues[i]["start"] > max_s and i < j - 1:
                break                     # lùi i chỉ làm cảnh dài thêm
            c = best[i] + cost(i, j - 1)
            if c < best[j]:
                best[j], back[j] = c, i
    groups, j = [], n
    while j > 0:
        i = back[j]
        groups.append(cues[i:j])
        j = i
    return groups[::-1]


def scene_text(group):
    return re.sub(r"\s+", " ", " ".join(c["text"] for c in group)).strip()


# ----------------------------------------------------------------- âm thanh
def _cut(src, dst, start, dur):
    """Cắt [start, start+dur] của src thành mp3 mono 44.1 kHz (giải mã chính xác tới mẫu)."""
    tmp = dst + ".tmp.mp3"
    cmd = [common.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", src,
           "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-vn", "-ac", "1", "-ar", "44100",
           "-c:a", "libmp3lame", "-b:a", "160k", tmp]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not os.path.exists(tmp):
        raise ImportFailed("Không cắt được âm thanh (ffmpeg): %s" % (r.stderr or "").strip()[-300:])
    os.replace(tmp, dst)


def _cue_words(text, a, b, silences):
    """Mốc từng âm tiết của một phụ đề trong cửa sổ [a, b] (giây, tính trong file cảnh).

    Dùng lại bộ ước lượng của tts.common: chia theo số chữ cái, bỏ lặng đầu/cuối cửa sổ và
    ghép khoảng lặng giữa câu với dấu phẩy/chấm."""
    win = max(b - a, 0.05)
    inner = [(max(x, a) - a, min(y, b) - a) for x, y in silences if y > a and x < b]
    inner = [(x, y) for x, y in inner if y - x > 0.01]
    words = common.estimate_words(text, win, inner)
    return [{"t": round(w["t"] + a, 3), "d": w["d"], "w": w["w"]} for w in words]


def _scene_bounds(groups, total):
    """Khoảng cắt [đầu, cuối] của từng cảnh: từ đầu phụ đề đầu tới cuối phụ đề cuối, đệm PAD,
    không chồng lên cảnh bên cạnh."""
    spans = [[g[0]["start"], g[-1]["end"]] for g in groups]
    out = [[max(0.0, s - PAD), min(total, e + PAD)] for s, e in spans]
    for k in range(len(spans) - 1):
        a, b = spans[k][1], spans[k + 1][0]
        if b - a < 2 * PAD:               # khe hẹp: cắt ở giữa
            mid = max(a, (a + b) / 2.0)
            out[k][1] = min(out[k][1], mid)
            out[k + 1][0] = max(out[k + 1][0], mid)
    return out


def import_project(srt_text, audio_path, project_dir, on_stage=lambda msg: None,
                   target=5.5, min_s=3.0, max_s=9.0):
    """Nhập SRT (+ bản thu). Trả về:

      {"shots_text": [lời cảnh 1, ...],
       "audio_mode": "own" | "tts",
       "scenes": [{"start", "end", "duration", "text", "cues": n}],   # theo thời gian gốc của SRT
       "total": tổng thời lượng phụ đề (giây)}

    Có audio_path: ghi project_dir/audio/shot-NN/voice.mp3 + voice.json cho từng cảnh.
    """
    on_stage("Đang đọc phụ đề…")
    cues = parse_srt(srt_text)
    if not cues:
        raise ImportFailed("Không đọc được dòng phụ đề nào. Kiểm tra lại file SRT (cần dạng "
                           "'00:00:01,000 --> 00:00:03,500' và lời bên dưới).")
    groups = group_cues(cues, target, min_s, max_s)
    texts = [scene_text(g) for g in groups]
    scenes = [{"start": g[0]["start"], "end": g[-1]["end"],
               "duration": round(g[-1]["end"] - g[0]["start"], 3), "text": t, "cues": len(g)}
              for g, t in zip(groups, texts)]
    result = {"shots_text": texts, "audio_mode": "tts", "scenes": scenes,
              "total": round(cues[-1]["end"] - cues[0]["start"], 3)}
    if not audio_path:
        return result

    if not os.path.exists(audio_path):
        raise ImportFailed("Không tìm thấy file âm thanh: %s" % audio_path)
    if not audio_path.lower().endswith(AUDIO_EXTS):
        raise ImportFailed("Định dạng âm thanh chưa hỗ trợ. Dùng mp3, wav hoặc m4a.")
    on_stage("Đang đo độ dài bản thu…")
    try:
        total, _ = common.probe_audio(audio_path)
    except common.TTSError as exc:
        raise ImportFailed("Không đọc được file âm thanh: %s" % exc) from None
    if cues[0]["start"] >= total:
        raise ImportFailed("Phụ đề bắt đầu ở %.1fs nhưng bản thu chỉ dài %.1fs — có phải nhầm file?"
                           % (cues[0]["start"], total))

    bounds = _scene_bounds(groups, total)
    for k, (g, text, (a, b)) in enumerate(zip(groups, texts, bounds)):
        on_stage("Đang cắt giọng cảnh %d/%d…" % (k + 1, len(groups)))
        out_dir = os.path.join(project_dir, "audio", "shot-%02d" % (k + 1))
        os.makedirs(out_dir, exist_ok=True)
        mp3 = os.path.abspath(os.path.join(out_dir, "voice.mp3"))
        if b - a < 0.1:
            raise ImportFailed("Cảnh %d nằm ngoài bản thu (%.1f–%.1fs)." % (k + 1, a, b))
        _cut(audio_path, mp3, a, b - a)
        clip_len, silences = common.probe_audio(mp3)
        words = []
        for c in g:
            ca, cb = max(0.0, c["start"] - a), min(clip_len, c["end"] - a)
            if cb - ca < 0.05:
                cb = min(clip_len, ca + 0.05)
            words += _cue_words(c["text"], ca, cb, silences)
        # mốc phải tăng dần (phụ đề chồng nhau trong SRT thì kéo về sau)
        for i in range(1, len(words)):
            if words[i]["t"] < words[i - 1]["t"]:
                words[i]["t"] = words[i - 1]["t"]
        info = common.finalize(out_dir, text, None, words, OWN_VOICE, audio_path=mp3)
        # duration = cả đoạn cắt (gồm phần đệm), để không cụt hơi cuối
        if clip_len > info["duration"]:
            info["duration"] = round(clip_len, 3)
            jpath = os.path.join(out_dir, "voice.json")
            with open(jpath + ".tmp", "w", encoding="utf-8") as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
            os.replace(jpath + ".tmp", jpath)
        scenes[k]["cut"] = [round(a, 3), round(b, 3)]
    result["audio_mode"] = "own"
    return result
