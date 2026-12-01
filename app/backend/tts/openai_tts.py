# -*- coding: utf-8 -*-
"""
OpenAI TTS
==========
POST /v1/audio/speech trả mp3 thuần, không có mốc thời gian -> ước lượng từ khoảng lặng.
Model gpt-4o-mini-tts bỏ qua tham số speed, nên với model đó app tự đổi tốc độ bằng ffmpeg atempo.
"""
import os
import subprocess
import tempfile

from . import common

NAME = "OpenAI"
URL = "https://api.openai.com/v1/audio/speech"

META = {
    "id": "openai",
    "name": "OpenAI TTS",
    "description": "Giọng đa ngôn ngữ của OpenAI, đọc được tiếng Việt (giọng hơi lơ lớ). "
                   "Trả phí theo ký tự. Mốc thời gian được ước lượng.",
    "free": False,
    "timestamps": "estimated",
    "fields": [
        {"key": "api_key", "label": "Khoá API", "type": "password", "required": True, "default": "",
         "options": [], "help": "platform.openai.com → API keys."},
        {"key": "model", "label": "Model", "type": "text", "required": True, "default": "gpt-4o-mini-tts",
         "options": [], "help": "Ví dụ gpt-4o-mini-tts, tts-1, tts-1-hd."},
    ],
    "voices": [{"id": v, "label": v.capitalize(), "gender": g} for v, g in [
        ("alloy", "trung tính"), ("ash", "nam"), ("coral", "nữ"), ("echo", "nam"), ("fable", "nam"),
        ("nova", "nữ"), ("onyx", "nam"), ("sage", "nữ"), ("shimmer", "nữ")]],
    "voice_field_hint": "",
}

DEFAULT_MODEL = "gpt-4o-mini-tts"
DEFAULT_VOICE = "alloy"


def signature(cfg, voice, speed):
    model = ((cfg or {}).get("model") or DEFAULT_MODEL).strip()
    return "openai:%s:%s:%s" % (voice or DEFAULT_VOICE, model, common.speed_str(speed))


def _native_speed(model):
    return model.startswith("tts-1")


def atempo(audio, speed):
    """Đổi tốc độ mp3 bằng ffmpeg (giữ cao độ)."""
    d = tempfile.mkdtemp(prefix="tts-atempo-")
    src, dst = os.path.join(d, "in.mp3"), os.path.join(d, "out.mp3")
    with open(src, "wb") as f:
        f.write(audio)
    sp = max(0.5, min(2.0, float(speed)))
    r = subprocess.run([common.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                        "-filter:a", "atempo=%.4f" % sp, "-c:a", "libmp3lame", "-b:a", "128k", dst],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise common.TTSError("Không đổi được tốc độ đọc (ffmpeg): %s" % r.stderr.strip()[-300:])
    with open(dst, "rb") as f:
        out = f.read()
    for p in (src, dst):
        os.remove(p)
    os.rmdir(d)
    return out


def synthesize(cfg, text, out_dir, voice, speed, log=None, opener=None):
    key = common.require(cfg, "api_key", "khoá API", NAME)
    model = ((cfg or {}).get("model") or DEFAULT_MODEL).strip()
    voice = voice or DEFAULT_VOICE
    sp = max(0.25, min(4.0, float(speed)))
    payload = {"model": model, "input": text, "voice": voice, "response_format": "mp3"}
    if _native_speed(model):
        payload["speed"] = sp
    _, _, body = common.post_json(URL, NAME, payload, headers={"Authorization": "Bearer " + key,
                                                               "Accept": "audio/mpeg"}, opener=opener)
    if not body or body[:1] == b"{":
        raise common.TTSError("%s không trả về âm thanh: %s" % (NAME, common._provider_message(body)))
    if not _native_speed(model) and abs(sp - 1.0) > 1e-3:
        body = atempo(body, sp)
    return common.finalize_estimated(out_dir, text, body, signature(cfg, voice, speed))
