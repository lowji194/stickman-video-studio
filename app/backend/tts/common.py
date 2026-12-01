# -*- coding: utf-8 -*-
"""
Phần dùng chung cho mọi nhà cung cấp giọng đọc
==============================================
- TTSError: lỗi có thông điệp tiếng Việt, hiển thị thẳng cho người dùng.
- http_request: gọi HTTP bằng thư viện chuẩn, gom lỗi thành thông điệp dễ hiểu (không bao giờ ghi key).
- tokens / clean_word: tách văn bản thành âm tiết theo khoảng trắng, bỏ dấu câu bao quanh.
- make_lines / _align: cắt phụ đề theo dòng — giữ nguyên logic của skill/scripts/voice.py.
- probe_audio: đo độ dài + khoảng lặng của mp3 bằng ffmpeg (silencedetect).
- estimate_words: ước lượng mốc thời gian từng từ khi nhà cung cấp không trả timestamp.
- finalize: ghi voice.mp3 + voice.json theo đúng hợp đồng mà renderer cần.
"""
import json
import os
import re
import subprocess
import urllib.error
import urllib.request

TIMEOUT = 60
PUNCT_END = ",.!?;:…"
# dấu câu bao quanh một âm tiết (cả dấu câu kiểu Trung/Anh hay gặp trong lời đọc)
_EDGE_PUNCT = r"\s，。！？；：、,.!?;:…—\-–·\"'”“‘’（）()《》【】\[\]«»"


class TTSError(RuntimeError):
    """Lỗi giọng đọc với thông điệp tiếng Việt, hiển thị được cho người dùng.
    Lỗi HTTP kèm status và retry_after (giây, từ header Retry-After) để nhà cung cấp tự gửi lại."""

    status = None
    retry_after = None


# --------------------------------------------------------------- HTTP
def _provider_message(body):
    """Rút thông điệp lỗi của nhà cung cấp từ thân phản hồi (JSON hoặc văn bản)."""
    if not body:
        return ""
    try:
        text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    except Exception:                                          # noqa: BLE001
        return ""
    try:
        data = json.loads(text)
    except ValueError:
        return re.sub(r"\s+", " ", text).strip()[:300]
    return _dig_message(data)[:300]


def _dig_message(data):
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        return "; ".join(_dig_message(x) for x in data[:3])
    if isinstance(data, dict):
        for k in ("message", "msg", "detail", "error", "error_description", "status"):
            if k in data and data[k] not in (None, "", 0):
                v = _dig_message(data[k])
                if v:
                    return v
        return json.dumps(data, ensure_ascii=False)
    return str(data)


def http_request(url, provider_name, data=None, headers=None, method=None, timeout=TIMEOUT,
                 opener=None):
    """Gửi request, trả (status, headers, body bytes). Lỗi HTTP/mạng -> TTSError tiếng Việt.

    Không bao giờ đưa header (có key) vào thông điệp lỗi.
    """
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except Exception:                                      # noqa: BLE001
            body = b""
        err = http_error(provider_name, exc.code, body)
        try:
            err.retry_after = float(exc.headers.get("Retry-After"))
        except (TypeError, ValueError, AttributeError):
            pass
        raise err from None
    except urllib.error.URLError as exc:
        raise TTSError("Không kết nối được tới %s: %s. Kiểm tra mạng hoặc địa chỉ máy chủ."
                       % (provider_name, getattr(exc, "reason", exc))) from None
    except TimeoutError:
        raise TTSError("%s không phản hồi sau %d giây (hết thời gian chờ)."
                       % (provider_name, timeout)) from None
    except OSError as exc:
        raise TTSError("Lỗi mạng khi gọi %s: %s" % (provider_name, exc)) from None


def http_error(provider_name, status, body):
    """Dựng TTSError tiếng Việt từ mã HTTP + thông điệp của nhà cung cấp."""
    msg = _provider_message(body)
    if status in (401, 403) or (status == 400 and "api key" in msg.lower()):
        head = "%s từ chối API key (%d)" % (provider_name, status)
    elif status == 402:
        head = "%s báo hết hạn mức / cần thanh toán (%d)" % (provider_name, status)
    elif status == 404:
        head = "%s không tìm thấy tài nguyên — kiểm tra giọng đọc, model hoặc vùng (404)" % provider_name
    elif status == 429:
        head = "%s đang giới hạn tần suất hoặc hết hạn mức (429)" % provider_name
    elif status >= 500:
        head = "Máy chủ %s đang lỗi (%d)" % (provider_name, status)
    else:
        head = "%s trả lỗi (%d)" % (provider_name, status)
    err = TTSError(head + (": " + msg if msg else ""))
    err.status = status
    return err


def post_json(url, provider_name, payload, headers=None, timeout=TIMEOUT, opener=None):
    """POST JSON, trả (status, headers, body bytes)."""
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    h.update(headers or {})
    return http_request(url, provider_name, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                        headers=h, method="POST", timeout=timeout, opener=opener)


def parse_json(body, provider_name):
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise TTSError("%s trả về dữ liệu không đọc được (không phải JSON)." % provider_name) from None


def require(cfg, key, label, provider_name):
    v = (cfg or {}).get(key)
    if isinstance(v, str):
        v = v.strip()
    if not v:
        raise TTSError("Chưa nhập %s cho %s. Vào Cài đặt giọng đọc để điền." % (label, provider_name))
    return v


# --------------------------------------------------------------- văn bản
def tokens(text):
    """Âm tiết/từ theo khoảng trắng — tiếng Việt: mỗi âm tiết một token."""
    return text.split()


def clean_word(tok):
    """Bỏ dấu câu bao quanh token; nếu token toàn dấu câu thì giữ nguyên để không mất vị trí."""
    w = re.sub(r"^[%s]+|[%s]+$" % (_EDGE_PUNCT, _EDGE_PUNCT), "", tok)
    return w or tok


def strip_punct(s):
    """Bỏ dấu câu và khoảng trắng — giống voice.strip_punct, dùng để đối chiếu “văn bản sạch”."""
    return re.sub(r"[\s，。！？；：、,.!?;:…—\-·\"'”“‘’（）()《》【】\[\]]", "", s)


def make_lines(text, max_len=16):
    """Cắt lời đọc thành các dòng phụ đề vừa một màn hình (y hệt voice.make_lines)."""
    text = re.sub(r"\s+", " ", text.strip())
    sents = re.findall(r"[^。！？!?…]+[。！？!?…]?", text)
    lines = []
    for s in sents:
        s = s.strip()
        if not s:
            continue
        if len(s) <= max_len:
            lines.append(s)
            continue
        subs = re.findall(r"[^，,、；;：:]+[，,、；;：:]?", s)
        buf = ""
        for sub in subs:
            if len(buf) + len(sub) <= max_len:
                buf += sub
            else:
                if buf:
                    lines.append(buf)
                buf = sub
        if buf:
            lines.append(buf)
    out = []
    for ln in lines:
        if out and len(out[-1]) + len(ln) <= max_len + 4:
            out[-1] += ln
        else:
            out.append(ln)
    # cắt cứng lần cuối để mỗi dòng không vượt max_len (tránh tràn khung 1080)
    hard = []
    for ln in out:
        ln = ln.strip()
        while len(ln) > max_len:
            hard.append(ln[:max_len].strip())
            ln = ln[max_len:].strip()
        if ln:
            hard.append(ln)
    return hard


def _align(lines, words):
    """Gộp mốc thời gian từng từ thành phụ đề theo dòng, dựa trên số ký tự sạch (y hệt voice._align)."""
    subs = []
    wi = 0
    for line in lines:
        target = len(strip_punct(line))
        acc = ""
        start = end = None
        while wi < len(words) and len(acc) < target:
            w = words[wi]
            if start is None:
                start = w["t"]
            end = w["t"] + w["d"]
            acc += strip_punct(w["w"])
            wi += 1
        subs.append((start if start is not None else 0.0,
                     end if end is not None else (start or 0.0), line))
    fixed = []
    for i, (a, b, t) in enumerate(subs):
        nxt = subs[i + 1][0] if i + 1 < len(subs) else None
        if nxt is not None and b > nxt:
            b = nxt
        if nxt is not None and nxt - b > 0.35:
            b = b + 0.35
        fixed.append((a, max(b, a + 0.2), t))
    return fixed


# --------------------------------------------------------------- âm thanh
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                                          # noqa: BLE001
        return "ffmpeg"


def probe_audio(path, noise_db=-35, min_silence=0.18):
    """Giải mã mp3 bằng ffmpeg: trả (độ dài giây, [(bắt đầu, kết thúc) các khoảng lặng])."""
    cmd = [ffmpeg_exe(), "-hide_banner", "-nostats", "-i", path, "-af",
           "silencedetect=n=%sdB:d=%s" % (noise_db, min_silence), "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    err = r.stderr or ""
    if r.returncode != 0:
        raise TTSError("Không đọc được file âm thanh vừa tạo (ffmpeg): %s" % err.strip()[-300:])
    duration = None
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
    if m:
        duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    # thời lượng giải mã thực tế (chính xác hơn Duration ước theo bitrate)
    times = re.findall(r"time=(\d+):(\d+):([\d.]+)", err)
    if times:
        h, mi, s = times[-1]
        duration = int(h) * 3600 + int(mi) * 60 + float(s)
    if not duration:
        raise TTSError("Không xác định được độ dài file âm thanh.")
    silences, cur = [], None
    for line in err.splitlines():
        ms = re.search(r"silence_start:\s*(-?[\d.]+)", line)
        if ms:
            cur = max(0.0, float(ms.group(1)))
            continue
        me = re.search(r"silence_end:\s*(-?[\d.]+)", line)
        if me and cur is not None:
            silences.append((cur, min(float(me.group(1)), duration)))
            cur = None
    if cur is not None:                       # khoảng lặng kéo tới hết file
        silences.append((cur, duration))
    return duration, silences


def speech_bounds(duration, silences, edge=0.05):
    """Tách khoảng lặng đầu/cuối: trả (bắt đầu nói, kết thúc nói, [khoảng lặng ở giữa])."""
    start, end = 0.0, duration
    inner = []
    for a, b in silences:
        if a <= edge:
            start = max(start, b)
        elif b >= duration - edge:
            end = min(end, a)
        else:
            inner.append((a, b))
    if end <= start:                          # toàn bộ là lặng (giọng quá nhỏ) -> dùng cả file
        return 0.0, duration, []
    inner = [(a, b) for a, b in inner if a >= start and b <= end]
    return start, end, inner


TRIM_LEAD = 0.06           # giây giữ lại trước tiếng đầu tiên (không cụt phụ âm đầu)
TRIM_TRAIL = 0.15          # giây giữ lại sau tiếng cuối (hơi thở tự nhiên)


def tighten(info, lead=TRIM_LEAD, trail=TRIM_TRAIL):
    """Cắt khoảng lặng đầu/cuối của voice.mp3 (TTS thường chèn 0,3–0,9 s mỗi bên) và dời mốc
    thời gian từng chữ + phụ đề theo. Ghi đè voice.mp3 và voice.json, trả dict mới."""
    mp3 = info["audio"]
    duration, silences = probe_audio(mp3, noise_db=-40, min_silence=0.08)
    start, end, _ = speech_bounds(duration, silences)
    a = max(0.0, start - lead)
    b = min(duration, end + trail)
    if a < 0.03 and duration - b < 0.05:
        return info
    tmp = mp3 + ".trim.mp3"
    r = subprocess.run([ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", mp3,
                        "-ss", "%.3f" % a, "-to", "%.3f" % b, "-c:a", "libmp3lame", "-q:a", "2", tmp],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise TTSError("Không cắt được khoảng lặng của giọng đọc (ffmpeg): %s" % r.stderr.strip()[-300:])
    os.replace(tmp, mp3)
    length = b - a
    out = dict(info)
    out["words"] = [dict(w, t=round(min(max(0.0, w["t"] - a), length), 3)) for w in info["words"]]
    out["subs"] = [[round(max(0.0, s0 - a), 3), round(min(length, s1 - a), 3), t] for s0, s1, t in info["subs"]]
    out["duration"] = round(length, 3)
    return write_info(out)


def cut_audio(src, a, b, dst):
    """Cắt đoạn [a, b] giây của src ra mp3 dst (ghi qua tệp tạm rồi thay)."""
    tmp = dst + ".cut.mp3"
    r = subprocess.run([ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                        "-ss", "%.3f" % a, "-to", "%.3f" % b, "-c:a", "libmp3lame", "-q:a", "2", tmp],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise TTSError("Không cắt được giọng đọc (ffmpeg): %s" % r.stderr.strip()[-300:])
    os.replace(tmp, dst)


def media_duration(path):
    return probe_audio(path)[0]


# --------------------------------------------------------------- ước lượng mốc thời gian
SYLLABLE_CONST = 1.6        # thời gian cố định mỗi âm tiết, tính theo “số chữ cái”
PUNCT_BONUS = 1.2           # âm tiết đứng trước dấu câu thường được kéo dài
ONSET_LEAD = 0.1            # giây: lùi mốc đầu đoạn nói so với điểm hết khoảng lặng


def _weight(tok):
    letters = sum(1 for ch in tok if ch.isalnum())
    if letters == 0:
        return 0.3
    # chữ số đọc dài hơn nhiều so với một chữ cái (ví dụ “2025”)
    digits = sum(1 for ch in tok if ch.isdigit())
    w = letters + SYLLABLE_CONST + digits * 2.5
    if tok[-1] in PUNCT_END:
        w += PUNCT_BONUS
    return w


def _match_pauses(pause_clock, bound_clock, tol):
    """Ghép khoảng lặng với ranh giới cụm theo thứ tự (quy hoạch động, đơn điệu).

    pause_clock / bound_clock: vị trí trên “đồng hồ chỉ tính lúc nói”. Trả dict {chỉ số pause: chỉ số ranh giới}.
    Pause cách ranh giới quá tol thì bỏ qua (coi là chỗ lấy hơi trong câu).
    """
    P, B = len(pause_clock), len(bound_clock)
    if not P or not B:
        return {}
    INF = float("inf")
    SKIP = tol                                 # bỏ một pause tốn đúng bằng ngưỡng
    cost = [[INF] * (B + 1) for _ in range(P + 1)]
    back = [[None] * (B + 1) for _ in range(P + 1)]
    for j in range(B + 1):
        cost[0][j] = 0.0
    for i in range(1, P + 1):
        for j in range(0, B + 1):
            best, arg = cost[i - 1][j] + SKIP, ("skip", j)          # pause i-1 không ghép
            if j > 0:
                if cost[i][j - 1] < best:                           # ranh giới j-1 không có pause
                    best, arg = cost[i][j - 1], ("nob", j - 1)
                d = abs(pause_clock[i - 1] - bound_clock[j - 1])
                if d <= tol and cost[i - 1][j - 1] + d < best:
                    best, arg = cost[i - 1][j - 1] + d, ("match", j - 1)
            cost[i][j], back[i][j] = best, arg
    out, i, j = {}, P, B
    while i > 0:
        kind, pj = back[i][j]
        if kind == "match":
            out[i - 1] = pj
            i, j = i - 1, pj
        elif kind == "skip":
            i -= 1
        else:
            j = pj
    return out


def estimate_words(text, duration, silences):
    """Ước lượng {t, d, w} cho từng token khi nhà cung cấp không trả timestamp.

    1) Bỏ lặng đầu/cuối -> khoảng nói [s0, s1]; các khoảng lặng ở giữa là “pause”.
    2) Cắt văn bản thành cụm tại dấu câu; ghép pause với ranh giới cụm theo thứ tự (DP trên
       đồng hồ chỉ tính lúc nói, có ngưỡng sai lệch). Pause không ghép được thì vẫn bị trừ khỏi
       thời gian nói, chỉ là không ép ranh giới cụm vào đó.
    3) Trong mỗi đoạn nói, chia thời gian theo số chữ cái + hằng số mỗi âm tiết.
    Hoàn toàn tất định. len(kết quả) == len(text.split()).
    """
    toks = tokens(text)
    if not toks:
        return []
    s0, s1, pauses = speech_bounds(duration, silences)
    weights = [_weight(t) for t in toks]
    total_w = sum(weights)
    talk = (s1 - s0) - sum(b - a for a, b in pauses)
    if talk <= 0.05:
        talk, pauses = s1 - s0, []

    # đồng hồ “chỉ tính lúc nói” của pause (giữa pause) và của ranh giới cụm
    pause_clock, removed = [], 0.0
    for a, b in pauses:
        pause_clock.append((a - s0) - removed)
        removed += b - a
    bounds, cum = [], 0.0          # bounds: chỉ số token kết thúc cụm (không tính token cuối)
    bound_clock = []
    for k, t in enumerate(toks[:-1]):
        cum += weights[k]
        if t[-1] in PUNCT_END:
            bounds.append(k)
            bound_clock.append(cum / total_w * talk)
    tol = max(0.6, 0.18 * talk)
    match = _match_pauses(pause_clock, bound_clock, tol)

    # chia token thành các đoạn theo ranh giới đã ghép
    cut_after = {}                 # token k -> pause (a, b) ngay sau nó
    for pi, bj in match.items():
        cut_after[bounds[bj]] = pauses[pi]
    unmatched = [pauses[pi] for pi in range(len(pauses)) if pi not in match]

    # mốc của một từ nên hơi sớm hơn lúc tiếng vượt ngưỡng -35dB (phụ âm đầu nhỏ tiếng):
    # lùi đầu mỗi đoạn ONSET_LEAD giây nhưng không lấn quá nửa khoảng lặng phía trước
    segments, seg_start, first = [], max(0.0, s0 - ONSET_LEAD), 0
    for k in range(len(toks)):
        if k in cut_after or k == len(toks) - 1:
            seg_end = cut_after[k][0] if k in cut_after else s1
            segments.append((first, k, seg_start, seg_end))
            if k in cut_after:
                pa, pb = cut_after[k]
                seg_start = max(pb - ONSET_LEAD, (pa + pb) / 2)
            first = k + 1

    words = []
    for first, last, a, b in segments:
        gaps = [(x, y) for x, y in unmatched if x >= a and y <= b]
        span = (b - a) - sum(y - x for x, y in gaps)
        if span <= 0.02:
            gaps, span = [], max(b - a, 0.02)
        sw = sum(weights[first:last + 1])

        def to_real(c, starting):
            """Đổi vị trí trên đồng hồ nói sang thời gian thật, nhảy qua các pause không ghép."""
            t = a + c
            for x, y in gaps:
                if t > x + 1e-9 or (starting and abs(t - x) <= 1e-9):
                    t += y - x
                else:
                    break
            return t

        c = 0.0
        for k in range(first, last + 1):
            c_end = c + weights[k] / sw * span
            ts = to_real(c, True)
            te = to_real(c_end, False)
            words.append({"t": round(ts, 3), "d": round(max(te - ts, 0.01), 3),
                          "w": clean_word(toks[k])})
            c = c_end
    return words


def words_from_tokens(toks, starts, ends):
    """Ghép danh sách token với mốc bắt đầu/kết thúc (đã sửa cho tăng dần)."""
    out = []
    for tok, a, b in zip(toks, starts, ends):
        out.append({"t": round(a, 3), "d": round(max(b - a, 0.01), 3), "w": clean_word(tok)})
    return out


# --------------------------------------------------------------- ghi kết quả
def finalize(out_dir, text, audio_bytes, words, signature, max_len=16, audio_path=None):
    """Ghi voice.mp3 (nếu có bytes) + voice.json, trả dict theo hợp đồng renderer."""
    os.makedirs(out_dir, exist_ok=True)
    mp3 = os.path.abspath(audio_path or os.path.join(out_dir, "voice.mp3"))
    if audio_bytes is not None:
        tmp = mp3 + ".tmp"
        with open(tmp, "wb") as f:
            f.write(audio_bytes)
        os.replace(tmp, mp3)
    lines = make_lines(text, max_len=max_len)
    subs = _align(lines, words)
    duration = max([b for _, b, _ in subs] + [0.0])
    if words:
        duration = max(duration, words[-1]["t"] + words[-1]["d"])
    info = {
        "audio": mp3,
        "duration": round(duration, 3),
        "text": text,
        "voice": signature,
        "words": words,
        "subs": [[round(a, 3), round(b, 3), t] for a, b, t in subs],
    }
    return write_info(info)


def write_info(info):
    """Ghi voice.json cạnh voice.mp3 (ghi tệp tạm rồi thay để không bao giờ để lại json dở)."""
    jpath = os.path.join(os.path.dirname(info["audio"]), "voice.json")
    with open(jpath + ".tmp", "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    os.replace(jpath + ".tmp", jpath)
    return info


def finalize_estimated(out_dir, text, audio_bytes, signature, max_len=16):
    """Dành cho nhà cung cấp không có timestamp: ghi mp3, đo khoảng lặng, ước lượng từ rồi ghi json."""
    os.makedirs(out_dir, exist_ok=True)
    mp3 = os.path.abspath(os.path.join(out_dir, "voice.mp3"))
    with open(mp3 + ".tmp", "wb") as f:
        f.write(audio_bytes)
    os.replace(mp3 + ".tmp", mp3)
    duration, silences = probe_audio(mp3)
    words = estimate_words(text, duration, silences)
    return finalize(out_dir, text, None, words, signature, max_len=max_len, audio_path=mp3)


def speed_str(speed):
    return "%g" % round(float(speed), 2)
