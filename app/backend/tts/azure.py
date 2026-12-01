# -*- coding: utf-8 -*-
"""
Azure AI Speech (REST)
======================
Cùng bộ giọng Neural với Edge nhưng qua tài khoản Azure (ổn định, có SLA). REST không trả mốc
thời gian -> ước lượng từ khoảng lặng.
"""
from xml.sax.saxutils import escape, quoteattr

from . import common
from .edge import META as EDGE_META, rate_of

NAME = "Azure Speech"

META = {
    "id": "azure",
    "name": "Azure AI Speech",
    "description": "Giọng Neural của Microsoft qua tài khoản Azure — ổn định hơn bản Edge miễn phí. "
                   "Gói F0 miễn phí 500.000 ký tự/tháng. Mốc thời gian được ước lượng.",
    "free": False,
    "timestamps": "estimated",
    "fields": [
        {"key": "api_key", "label": "Khoá API (Key 1 hoặc Key 2)", "type": "password", "required": True,
         "default": "", "options": [], "help": "Azure Portal → tài nguyên Speech → Keys and Endpoint."},
        {"key": "region", "label": "Vùng (region)", "type": "text", "required": True,
         "default": "southeastasia", "options": [],
         "help": "Vùng của tài nguyên Speech, ví dụ southeastasia, eastus."},
    ],
    "voices": list(EDGE_META["voices"]),
    "voice_field_hint": "",
}

DEFAULT_VOICE = "vi-VN-NamMinhNeural"


def signature(cfg, voice, speed):
    return "azure:%s:%s" % (voice or DEFAULT_VOICE, common.speed_str(speed))


def build_ssml(text, voice, speed):
    return ("<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='vi-VN'>"
            "<voice name=%s><prosody rate=%s>%s</prosody></voice></speak>"
            % (quoteattr(voice), quoteattr(rate_of(speed)), escape(text)))


def synthesize(cfg, text, out_dir, voice, speed, log=None, opener=None):
    key = common.require(cfg, "api_key", "khoá API", NAME)
    region = common.require(cfg, "region", "vùng (region)", NAME).lower().replace(" ", "")
    voice = voice or DEFAULT_VOICE
    url = "https://%s.tts.speech.microsoft.com/cognitiveservices/v1" % region
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
        "User-Agent": "video-demo-tts",
    }
    status, _, body = common.http_request(url, NAME, data=build_ssml(text, voice, speed).encode("utf-8"),
                                          headers=headers, method="POST", opener=opener)
    if not body:
        raise common.TTSError("%s không trả về âm thanh (%d)." % (NAME, status))
    return common.finalize_estimated(out_dir, text, body, signature(cfg, voice, speed))
