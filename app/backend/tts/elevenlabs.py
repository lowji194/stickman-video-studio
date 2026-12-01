# -*- coding: utf-8 -*-
"""
ElevenLabs
==========
Endpoint with-timestamps trả âm thanh base64 kèm mốc thời gian từng ký tự; gộp ký tự thành từ
theo khoảng trắng.
"""
import base64
import json
import os
import re
import tempfile
import time
import urllib.parse

from . import common

NAME = "ElevenLabs"
URL = "https://api.elevenlabs.io/v1/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128"

META = {
    "id": "elevenlabs",
    "name": "ElevenLabs",
    "description": "Giọng rất tự nhiên, nhiều cảm xúc (thẻ cảm xúc với model v3/v4), hỗ trợ tiếng Việt. "
                   "Có mốc thời gian chuẩn từng ký tự. Gói miễn phí có hạn mức nhỏ.",
    "free": False,
    "timestamps": "native",
    "fields": [
        {"key": "api_key", "label": "Khoá API", "type": "password", "required": True, "default": "",
         "options": [], "help": "elevenlabs.io → Profile → API Keys (cần quyền Text to Speech)."},
        {"key": "model_id", "label": "Model", "type": "select", "required": True,
         "default": "eleven_v4_turbo",
         "options": [
             {"value": "eleven_v4_turbo", "label": "Eleven v4 Turbo (rẻ, có thẻ cảm xúc, khuyên dùng)"},
             {"value": "eleven_v4", "label": "Eleven v4 (chất lượng cao nhất, giá gấp đôi)"},
             {"value": "eleven_v3", "label": "Eleven v3 (biểu cảm, có thẻ cảm xúc)"},
             {"value": "eleven_flash_v2_5", "label": "Flash v2.5 (rẻ, không có thẻ cảm xúc)"},
         ],
         "help": "Model đọc tiếng Việt. v4 Turbo / v4 / v3 đọc theo thẻ cảm xúc Claude chèn vào từng câu "
                 "([excited], [laughs]…); Multilingual v2 không hỗ trợ tiếng Việt nên đã bỏ."},
    ],
    "voices": [{"id": "eGSd0uV8dNQnZuEEX9lu", "label": "Adam Dopamint", "gender": "nam"}],
    "voice_field_hint": "",
}

# gói đang dùng cho 3 yêu cầu chạy song song (quá thì 429 "Too many concurrent requests")
MAX_CONCURRENCY = 3
RETRY_WAITS = (2, 5, 10)                        # giây chờ trước mỗi lần thử lại khi vẫn bị 429 song song
DEFAULT_VOICE = "eGSd0uV8dNQnZuEEX9lu"          # Adam Dopamint (thư viện giọng, cần gói trả phí)

DEFAULT_MODEL = "eleven_v4_turbo"
# model cũ trong config: Multilingual v2 không đọc tiếng Việt, Turbo v2.5 đã ngừng (ElevenLabs khuyên Flash v2.5)
_LEGACY = {"eleven_multilingual_v2": DEFAULT_MODEL, "eleven_turbo_v2_5": "eleven_flash_v2_5"}
TAG_MODELS = {"eleven_v3", "eleven_v4", "eleven_v4_turbo"}
_TAG = re.compile(r"\[[^\[\]]*\]")
# giữ giọng ổn định hơn mặc định 0,5 (bớt phóng đại cảm xúc, cao độ không nhảy); v3 chỉ nhận 0 / 0,5 / 1
STABILITY = 0.6
STABILITY_BY_MODEL = {"eleven_v3": 0.5}
JOINT_MAX_CHARS = 2500                          # mỗi lần đọc liền tối đa bấy nhiêu ký tự (v3 giới hạn 5000)
# đổi khi cách đọc đổi (tham số giọng, đọc liền) để giọng cũ được đọc lại
STYLE = "j2"
# đọc được từ tiếng Anh trong câu tiếng Việt: lời gửi đi giữ nguyên chữ tiếng Anh (đúng chính tả: "to-do list"),
# không phiên âm kiểu Việt, không ép language_code (anh Khánh nghe thử thấy tự nhiên hơn, 10/2026)
NATIVE_ENGLISH = True


def model_id(cfg):
    m = (cfg or {}).get("model_id") or DEFAULT_MODEL
    return _LEGACY.get(m, m)


def supports_tags(cfg):
    """Model đọc được thẻ cảm xúc dạng [excited] (thẻ không phát thành tiếng)."""
    return model_id(cfg) in TAG_MODELS


def signature(cfg, voice, speed):
    return "elevenlabs:%s:%s:%s:%s" % (voice or "", model_id(cfg), common.speed_str(speed), STYLE)


def alignment_to_words(text, alignment):
    """Ký tự + mốc bắt đầu/kết thúc -> [{t, d, w}] theo token cách nhau bởi khoảng trắng.

    Mốc của một từ lấy từ ký tự chữ/số đầu tiên tới ký tự chữ/số cuối (bỏ dấu câu dính kèm).
    Nếu số từ khớp text.split() thì lấy chữ từ văn bản gốc (giữ đúng dấu câu cho phụ đề).
    Thẻ cảm xúc [..] không phát thành tiếng nên bị bỏ như khoảng trắng.
    """
    chars = list(alignment.get("characters") or [])
    depth = 0
    for i, ch in enumerate(chars):
        if ch == "[":
            depth += 1
        if depth:
            chars[i] = " "
        if ch == "]" and depth:
            depth -= 1
    st = alignment.get("character_start_times_seconds") or []
    en = alignment.get("character_end_times_seconds") or []
    n = min(len(chars), len(st), len(en))
    groups, cur = [], []
    for i in range(n):
        if chars[i].isspace():
            if cur:
                groups.append(cur)
                cur = []
        else:
            cur.append(i)
    if cur:
        groups.append(cur)
    toks, starts, ends = [], [], []
    for g in groups:
        core = [i for i in g if any(ch.isalnum() for ch in chars[i])] or g
        toks.append("".join(chars[i] for i in g))
        starts.append(float(st[core[0]]))
        ends.append(float(en[core[-1]]))
    src = common.tokens(_TAG.sub(" ", text))
    if len(src) == len(toks):
        toks = src
    # đảm bảo tăng dần
    for i in range(1, len(starts)):
        if starts[i] < starts[i - 1]:
            starts[i] = starts[i - 1]
    for i in range(len(ends)):
        ends[i] = max(ends[i], starts[i] + 0.01)
    return common.words_from_tokens(toks, starts, ends)


def parse_response(text, data):
    """Trả (audio bytes, words) từ JSON của with-timestamps."""
    audio = _audio(data)
    align = data.get("alignment") or data.get("normalized_alignment")
    words = alignment_to_words(text, align) if align else []
    return audio, words


def _audio(data):
    b64 = data.get("audio_base64")
    if not b64:
        raise common.TTSError("%s không trả về âm thanh: %s" % (NAME, common._dig_message(data)[:200]))
    try:
        return base64.b64decode(b64)
    except (ValueError, TypeError):
        raise common.TTSError("%s trả âm thanh hỏng (base64 không hợp lệ)." % NAME) from None


def _request(cfg, text, voice, speed, opener=None, previous_text="", next_text=""):
    """Gọi with-timestamps, trả JSON. Kèm độ ổn định giọng và câu trước / sau làm ngữ cảnh (không ép ngôn ngữ để
    model tự đọc từ tiếng Anh); model không nhận tham số nào (400/422) thì gửi lại không có các tham số đó (lỗi này
    không tính ký tự).
    Quá số yêu cầu song song (429) thì chờ rồi thử lại; hết hạn mức thì báo ngay."""
    key = common.require(cfg, "api_key", "khoá API", NAME)
    voice = (voice or "").strip()
    if not voice:
        raise common.TTSError("Chưa nhập Voice ID cho %s." % NAME)
    model = model_id(cfg)
    payload = {"text": text, "model_id": model}
    settings = {"stability": STABILITY_BY_MODEL.get(model, STABILITY)}
    sp = float(speed)
    if abs(sp - 1.0) > 1e-3:
        settings["speed"] = max(0.7, min(1.2, sp))        # ElevenLabs chỉ nhận speed trong khoảng 0.7–1.2
    payload["voice_settings"] = settings
    if previous_text:
        payload["previous_text"] = previous_text
    if next_text:
        payload["next_text"] = next_text
    url = URL % urllib.parse.quote(voice, safe="")
    extras = True
    waits = list(RETRY_WAITS)
    while True:
        try:
            _, _, body = common.post_json(url, NAME, payload, headers={"xi-api-key": key}, opener=opener)
            return common.parse_json(body, NAME)
        except common.TTSError as exc:
            msg = str(exc)
            if extras and ("(400)" in msg or "(422)" in msg):
                extras = False
                payload.pop("previous_text", None)
                payload.pop("next_text", None)
                payload["voice_settings"].pop("stability", None)
                continue
            if waits and "(429)" in msg and "concurrent" in msg.lower():
                time.sleep(waits.pop(0))
                continue
            raise


def synthesize(cfg, text, out_dir, voice, speed, log=None, opener=None):
    data = _request(cfg, text, voice, speed, opener)
    audio, words = parse_response(text, data)
    sig = signature(cfg, voice, speed)
    if not words:
        return common.finalize_estimated(out_dir, text, audio, sig)
    return common.finalize(out_dir, text, audio, words, sig)


SNAP_BEFORE, SNAP_AFTER = 0.35, 0.8             # tìm khoảng lặng thật quanh điểm cắt theo mốc (mốc hay báo sớm)


SNAP_MIN_SENT = 0.25                            # câu ngắn nhất sau khi cắt ("Sai!") tính bằng giây
SNAP_DRIFT_MAX = 0.8                            # độ trễ mốc mang sang câu sau tối đa


def _snap_cut(nominal, silences, before=SNAP_BEFORE, after=SNAP_AFTER, floor=None, drift=0.0):
    """Điểm cắt giữa hai câu: giữa khoảng lặng thật dài nhất (ưu tiên gần mốc + độ trễ `drift` của điểm cắt trước)
    trong [nominal - before, nominal + after + drift], không sớm hơn `floor`; không có khoảng lặng nào thì giữ mốc
    (đã cộng drift, kẹp trong khung)."""
    lo, hi = nominal - before, nominal + after + drift
    if floor is not None:
        lo = max(lo, floor)
    center = nominal + drift
    best, score = None, None
    for a, b in silences:
        a2, b2 = max(a, lo), min(b, hi)
        if b2 <= a2:
            continue
        mid = (a2 + b2) / 2 if (a < lo or b > hi) else (a + b) / 2
        sc = (b2 - a2) - 0.3 * abs(mid - center)
        if score is None or sc > score:
            best, score = mid, sc
    if best is not None:
        return best
    return min(max(center, lo), hi) if lo < hi else lo


def _snap_cuts(bounds, silences):
    """Các điểm cắt giữa câu liền kề (bounds: (giây bắt đầu, giây nói xong) theo mốc ký tự). Cắt lần lượt: mốc
    ElevenLabs hay trễ đều cả đoạn (đo được +0,3–0,7 s) nên độ lệch của điểm cắt trước được mang sang điểm sau, và
    mỗi câu dài ít nhất SNAP_MIN_SENT giây sau khi cắt — trước đây hai điểm cắt quanh câu rất ngắn ("Sai!") bám
    cùng một khoảng lặng, câu đó rỗng và tiếng của nó lọt sang câu sau (anh Khánh, 11/2026)."""
    cuts, drift, prev = [], 0.0, 0.0
    for k in range(len(bounds) - 1):
        nominal = (bounds[k][1] + bounds[k + 1][0]) / 2
        floor = prev + SNAP_MIN_SENT if k else None
        c = _snap_cut(nominal, silences, floor=floor, drift=drift)
        cuts.append(c)
        drift = min(max(c - nominal, 0.0), SNAP_DRIFT_MAX)
        prev = c
    return cuts


def _keep_debug(d, audio, texts, align, cuts):
    """Giữ bản đọc liền + mốc gốc cạnh câu đầu của khối (joint.mp3 / joint.json) để soát lỗi cắt sau này."""
    try:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "joint.mp3"), "wb") as f:
            f.write(audio)
        with open(os.path.join(d, "joint.json"), "w", encoding="utf-8") as f:
            json.dump({"texts": texts, "cuts": cuts, "alignment": align}, f, ensure_ascii=False)
    except OSError:
        pass


def synthesize_joint(cfg, texts, out_dirs, voice, speed, previous_text="", next_text="", opener=None):
    """Đọc liền nhiều câu trong MỘT lần gọi (giọng kể một mạch, cảm xúc lên xuống tự nhiên như người thật) rồi cắt
    theo mốc từng ký tự: mỗi câu ghi out_dirs[k]/voice.mp3 + voice.json như synthesize. Điểm cắt là giữa
    khoảng lặng THẬT gần mốc nhất giữa hai câu (_snap_cut); thẻ cảm xúc đầu câu (vd. tiếng cười) thuộc về câu đó.
    previous_text / next_text: lời ngay trước / sau khối này (ngữ cảnh, không đọc). Trả list dict voice.json."""
    full = " ".join(texts)
    data = _request(cfg, full, voice, speed, opener, previous_text, next_text)
    audio = _audio(data)
    align = data.get("alignment") or {}
    chars = align.get("characters") or []
    st = align.get("character_start_times_seconds") or []
    en = align.get("character_end_times_seconds") or []
    if "".join(chars) != full or len(st) != len(chars) or len(en) != len(chars):
        raise common.TTSError("%s trả mốc thời gian không khớp lời, không cắt được từng câu." % NAME)
    spans, pos = [], 0                                        # (ký tự đầu, ký tự cuối + 1) của từng câu
    for t in texts:
        spans.append((pos, pos + len(t)))
        pos += len(t) + 1
    bounds = []                                               # (giây bắt đầu nói, giây nói xong) từng câu
    for a, b in spans:
        idx = [i for i in range(a, b) if not chars[i].isspace()]
        said = [i for i in idx if chars[i].isalnum()] or idx
        bounds.append((float(st[idx[0]]), float(en[said[-1]])))
    sig = signature(cfg, voice, speed)
    tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    try:
        tmp.write(audio)
        tmp.close()
        total, silences = common.probe_audio(tmp.name, noise_db=-40, min_silence=0.05)
        # mốc ElevenLabs có lúc lệch tiếng thật tới ~0,5 s (đo được: 12 câu đầu báo sớm 0,35–0,5 s, cắt giữa chữ
        # nên nghe giật) -> mỗi điểm cắt bám vào khoảng lặng thật gần nhất, mốc chữ của câu dời theo độ lệch đó
        cuts = _snap_cuts(bounds, silences)
        shift = [c - (bounds[k][1] + bounds[k + 1][0]) / 2 for k, c in enumerate(cuts)]
        _keep_debug(out_dirs[0], audio, texts, align, cuts)
        out = []
        for k, ((a, b), text, d) in enumerate(zip(spans, texts, out_dirs)):
            c0 = 0.0 if k == 0 else cuts[k - 1]
            c1 = total if k == len(texts) - 1 else cuts[k]
            near = [shift[j] for j in (k - 1, k) if 0 <= j < len(shift)]
            off = sum(near) / len(near) if near else 0.0
            os.makedirs(d, exist_ok=True)
            mp3 = os.path.abspath(os.path.join(d, "voice.mp3"))
            common.cut_audio(tmp.name, c0, c1, mp3)
            sub = {"characters": chars[a:b],
                   "character_start_times_seconds": [min(max(0.0, x + off - c0), c1 - c0) for x in st[a:b]],
                   "character_end_times_seconds": [min(max(0.0, x + off - c0), c1 - c0) for x in en[a:b]]}
            out.append(common.finalize(d, text, None, alignment_to_words(text, sub), sig, audio_path=mp3))
        return out
    finally:
        try:
            os.remove(tmp.name)
        except OSError:
            pass
