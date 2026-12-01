# -*- coding: utf-8 -*-
"""
FPT.AI Text-to-Speech v5
========================
POST văn bản thô (UTF-8) kèm header api-key / voice / speed -> JSON có link "async" tới file mp3.
File được tạo bất đồng bộ (vài giây tới ~2 phút) nên phải hỏi lại link mỗi giây tới khi có âm thanh.
Không có mốc thời gian -> ước lượng từ khoảng lặng.
"""
import time
import urllib.error
import urllib.request

from . import common

NAME = "FPT.AI"
URL = "https://api.fpt.ai/hmi/tts/v5"
POLL_EVERY = 1.0
POLL_MAX = 90.0

META = {
    "id": "fpt",
    "name": "FPT.AI",
    "description": "Giọng tiếng Việt bản địa của FPT, có giọng ba miền Bắc – Trung – Nam. "
                   "Có gói dùng thử miễn phí. Mốc thời gian được ước lượng.",
    "free": False,
    "timestamps": "estimated",
    "fields": [
        {"key": "api_key", "label": "Khoá API", "type": "password", "required": True, "default": "",
         "options": [], "help": "console.fpt.ai → tạo dự án → API key của Text to Speech."},
    ],
    "voices": [
        {"id": "banmai", "label": "Ban Mai (miền Bắc)", "gender": "nữ"},
        {"id": "thuminh", "label": "Thu Minh (miền Bắc)", "gender": "nữ"},
        {"id": "leminh", "label": "Lê Minh (miền Bắc)", "gender": "nam"},
        {"id": "myan", "label": "Mỹ An (miền Trung)", "gender": "nữ"},
        {"id": "giahuy", "label": "Gia Huy (miền Trung)", "gender": "nam"},
        {"id": "lannhi", "label": "Lan Nhi (miền Nam)", "gender": "nữ"},
        {"id": "linhsan", "label": "Linh San (miền Nam)", "gender": "nữ"},
        {"id": "minhquang", "label": "Minh Quang (miền Nam)", "gender": "nam"},
    ],
    "voice_field_hint": "",
}

DEFAULT_VOICE = "banmai"


def fpt_speed(speed):
    """Tốc độ 1.0 -> 0; mỗi nấc FPT ≈ 10%, giới hạn -3..3."""
    return max(-3, min(3, int(round((float(speed) - 1.0) * 10))))


def signature(cfg, voice, speed):
    return "fpt:%s:%s" % (voice or DEFAULT_VOICE, common.speed_str(speed))


def _looks_like_audio(body, headers):
    ctype = ""
    for k, v in (headers or {}).items():
        if k.lower() == "content-type":
            ctype = v.lower()
    if "audio" in ctype or "mpeg" in ctype or "octet-stream" in ctype:
        return len(body) > 0
    # khung MP3 (0xFFEx) hoặc thẻ ID3
    return len(body) > 64 and (body[:3] == b"ID3" or (body[0] == 0xFF and body[1] & 0xE0 == 0xE0))


def poll_audio(url, opener=None, sleep=time.sleep, clock=time.monotonic,
               every=POLL_EVERY, max_wait=POLL_MAX):
    """Hỏi link async tới khi trả 200 kèm âm thanh. 404/403 = chưa xong (file chưa có)."""
    open_fn = opener or urllib.request.urlopen
    t0 = clock()
    last = ""
    while True:
        try:
            with open_fn(urllib.request.Request(url, method="GET"), timeout=common.TIMEOUT) as resp:
                body = resp.read()
                if resp.status == 200 and _looks_like_audio(body, dict(resp.headers)):
                    return body
                last = "phản hồi %d chưa có âm thanh" % resp.status
        except urllib.error.HTTPError as exc:
            if exc.code not in (403, 404, 409, 425, 500, 502, 503, 504):
                raise common.http_error(NAME, exc.code, exc.read() if hasattr(exc, "read") else b"")
            last = "HTTP %d" % exc.code
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = str(getattr(exc, "reason", exc))
        if clock() - t0 >= max_wait:
            raise common.TTSError("%s chưa tạo xong file âm thanh sau %d giây (%s). Thử lại sau ít phút."
                                  % (NAME, max_wait, last))
        sleep(every)


def request_job(key, text, voice, speed, opener=None):
    """Gửi yêu cầu đọc, trả link async."""
    headers = {
        "api-key": key,
        "api_key": key,          # tài liệu FPT ghi cả hai kiểu, gửi cả hai cho chắc
        "voice": voice,
        "speed": str(fpt_speed(speed)),
        "format": "mp3",
        "Content-Type": "text/plain; charset=utf-8",
    }
    _, _, body = common.http_request(URL, NAME, data=text.encode("utf-8"), headers=headers,
                                     method="POST", opener=opener)
    data = common.parse_json(body, NAME)
    err = data.get("error", 0)
    if err not in (0, "0", None) or not data.get("async"):
        msg = data.get("message") or common._dig_message(data)
        low = str(msg).lower()
        if "key" in low or "auth" in low or "unauthor" in low:
            raise common.TTSError("%s từ chối API key: %s" % (NAME, msg))
        raise common.TTSError("%s báo lỗi (mã %s): %s" % (NAME, err, msg))
    return data["async"]


def synthesize(cfg, text, out_dir, voice, speed, log=None, opener=None, sleep=time.sleep,
               clock=time.monotonic):
    key = common.require(cfg, "api_key", "khoá API", NAME)
    voice = voice or DEFAULT_VOICE
    if len(text.strip()) < 3:
        raise common.TTSError("%s cần lời đọc dài tối thiểu 3 ký tự." % NAME)
    if len(text) > 5000:
        raise common.TTSError("%s chỉ nhận tối đa 5000 ký tự mỗi lần đọc." % NAME)
    link = request_job(key, text, voice, speed, opener=opener)
    audio = poll_audio(link, opener=opener, sleep=sleep, clock=clock)
    return common.finalize_estimated(out_dir, text, audio, signature(cfg, voice, speed))
