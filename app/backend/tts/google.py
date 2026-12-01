# -*- coding: utf-8 -*-
"""
Google Cloud Text-to-Speech (REST v1beta1)
==========================================
Neural2 / Wavenet / Standard: đặt <mark name="wN"/> trước mỗi token trong SSML và bật enableTimePointing ->
Google trả thời điểm bắt đầu của từng token. Kết thúc từ = mốc của từ kế tiếp; từ cuối = lúc hết tiếng nói.

Chirp 3 HD (giọng tự nhiên nhất, 30 giọng dùng chung mọi ngôn ngữ): không hỗ trợ <mark> / timepoints, nên gửi
văn bản thường và ước lượng mốc từ khoảng lặng như các nhà cung cấp không có timestamp. Tốc độ 0.25–2.0.
"""
import base64
import os
import urllib.parse
from xml.sax.saxutils import escape

from . import common

NAME = "Google Cloud TTS"
URL = "https://texttospeech.googleapis.com/v1beta1/text:synthesize?key=%s"

# tên giọng Chirp 3 HD theo tài liệu Google (docs/chirp3-hd)
_CHIRP_F = ("Achernar Aoede Autonoe Callirrhoe Despina Erinome Gacrux Kore Laomedeia Leda Pulcherrima "
            "Sulafat Vindemiatrix Zephyr").split()
_CHIRP_M = ("Achird Algenib Algieba Alnilam Charon Enceladus Fenrir Iapetus Orus Puck Rasalgethi Sadachbia "
            "Sadaltager Schedar Umbriel Zubenelgenubi").split()
_CHIRP = sorted([(n, "nữ") for n in _CHIRP_F] + [(n, "nam") for n in _CHIRP_M])

_V = [("vi-VN-Chirp3-HD-%s" % n, "Chirp 3 HD · %s (%s)" % (n, g), g) for n, g in _CHIRP] + [("vi-VN-Neural2-A", "Neural2 A", "nữ"), ("vi-VN-Neural2-D", "Neural2 D", "nam"),
      ("vi-VN-Wavenet-A", "Wavenet A", "nữ"), ("vi-VN-Wavenet-B", "Wavenet B", "nam"),
      ("vi-VN-Wavenet-C", "Wavenet C", "nữ"), ("vi-VN-Wavenet-D", "Wavenet D", "nam"),
      ("vi-VN-Standard-A", "Standard A", "nữ"), ("vi-VN-Standard-B", "Standard B", "nam"),
      ("vi-VN-Standard-C", "Standard C", "nữ"), ("vi-VN-Standard-D", "Standard D", "nam")]

META = {
    "id": "google",
    "name": "Google Cloud Text-to-Speech",
    "description": "Giọng tiếng Việt của Google: Chirp 3 HD (tự nhiên nhất, mốc thời gian ước lượng) và "
                   "Neural2/Wavenet/Standard (mốc thời gian chuẩn từng từ). Có hạn mức miễn phí hằng tháng, "
                   "cần bật API và tạo API key.",
    "free": False,
    "timestamps": "native",
    "fields": [
        {"key": "api_key", "label": "Khoá API", "type": "password", "required": True, "default": "",
         "options": [], "help": "Google Cloud Console → bật Cloud Text-to-Speech API → Credentials → "
                                "Create API key."},
    ],
    "voices": [{"id": v, "label": label, "gender": g} for v, label, g in _V],
    "voice_field_hint": "",
}

DEFAULT_VOICE = "vi-VN-Neural2-A"


def signature(cfg, voice, speed):
    return "google:%s:%s" % (voice or DEFAULT_VOICE, common.speed_str(speed))


def build_ssml(toks):
    parts = ['<mark name="w%d"/>%s' % (i, escape(t)) for i, t in enumerate(toks)]
    return "<speak>" + " ".join(parts) + "</speak>"


def timepoints_to_words(toks, timepoints, speech_end, pauses=()):
    """Mốc mark -> [{t, d, w}]; mark bị thiếu thì nội suy giữa hai mốc biết được.

    pauses: khoảng lặng giữa câu; từ nào “ôm” một khoảng lặng thì kết thúc tại đầu khoảng lặng đó.
    """
    n = len(toks)
    starts = [None] * n
    for tp in timepoints or []:
        name = tp.get("markName", "")
        if name.startswith("w") and name[1:].isdigit():
            i = int(name[1:])
            if 0 <= i < n and tp.get("timeSeconds") is not None:
                starts[i] = float(tp["timeSeconds"])
    known = [i for i in range(n) if starts[i] is not None]
    if not known:
        return None
    # nội suy / ngoại suy phần thiếu
    for i in range(n):
        if starts[i] is not None:
            continue
        prev = max([k for k in known if k < i], default=None)
        nxt = min([k for k in known if k > i], default=None)
        if prev is not None and nxt is not None:
            starts[i] = starts[prev] + (starts[nxt] - starts[prev]) * (i - prev) / (nxt - prev)
        elif prev is not None:
            rest = max(speech_end - starts[prev], 0.0)
            starts[i] = starts[prev] + rest * (i - prev) / (n - prev)
        else:
            starts[i] = starts[nxt] * i / max(nxt, 1)
    for i in range(1, n):
        starts[i] = max(starts[i], starts[i - 1])
    ends = [starts[i + 1] for i in range(n - 1)] + [max(speech_end, starts[-1] + 0.05)]
    for i in range(n):
        for a, b in pauses:
            if starts[i] + 0.05 < a < ends[i] and b <= ends[i] + 0.1:
                ends[i] = a
                break
    return common.words_from_tokens(toks, starts, ends)


def parse_response(data):
    b64 = data.get("audioContent")
    if not b64:
        raise common.TTSError("%s không trả về âm thanh: %s" % (NAME, common._dig_message(data)[:200]))
    try:
        audio = base64.b64decode(b64)
    except (ValueError, TypeError):
        raise common.TTSError("%s trả âm thanh hỏng (base64 không hợp lệ)." % NAME) from None
    return audio, data.get("timepoints") or []


def is_chirp(voice):
    return "-Chirp3-HD-" in (voice or "")


def _synthesize_chirp(key, text, out_dir, voice, speed, sig, opener=None):
    payload = {
        "input": {"text": text},
        "voice": {"languageCode": "vi-VN", "name": voice},
        "audioConfig": {"audioEncoding": "MP3", "speakingRate": max(0.25, min(2.0, float(speed)))},
    }
    _, _, body = common.post_json(URL % urllib.parse.quote(key, safe=""), NAME, payload, opener=opener)
    audio, _ = parse_response(common.parse_json(body, NAME))
    return common.finalize_estimated(out_dir, text, audio, sig)


def synthesize(cfg, text, out_dir, voice, speed, log=None, opener=None):
    key = common.require(cfg, "api_key", "khoá API", NAME)
    voice = voice or DEFAULT_VOICE
    if is_chirp(voice):
        return _synthesize_chirp(key, text, out_dir, voice, speed, signature(cfg, voice, speed), opener)
    toks = common.tokens(text)
    payload = {
        "input": {"ssml": build_ssml(toks)},
        "voice": {"languageCode": "vi-VN", "name": voice},
        "audioConfig": {"audioEncoding": "MP3", "speakingRate": max(0.25, min(4.0, float(speed)))},
        "enableTimePointing": ["SSML_MARK"],
    }
    _, _, body = common.post_json(URL % urllib.parse.quote(key, safe=""), NAME, payload, opener=opener)
    audio, timepoints = parse_response(common.parse_json(body, NAME))
    sig = signature(cfg, voice, speed)
    os.makedirs(out_dir, exist_ok=True)
    mp3 = os.path.abspath(os.path.join(out_dir, "voice.mp3"))
    with open(mp3 + ".tmp", "wb") as f:
        f.write(audio)
    os.replace(mp3 + ".tmp", mp3)
    duration, silences = common.probe_audio(mp3)
    _, speech_end, pauses = common.speech_bounds(duration, silences)
    words = timepoints_to_words(toks, timepoints, speech_end, pauses)
    if words is None:
        words = common.estimate_words(text, duration, silences)
    return common.finalize(out_dir, text, None, words, sig, audio_path=mp3)
