# -*- coding: utf-8 -*-
"""
Microsoft Edge (miễn phí, không cần key)
========================================
Dùng thư viện edge-tts, lấy mốc thời gian từng âm tiết qua WordBoundary (chuyển từ
skill/scripts/voice.py). Dịch vụ công cộng nên hay rớt (NoAudioReceived, hết thời gian chờ)
-> luôn thử lại nhiều lần, chờ tăng dần.
"""
import asyncio
import time

from . import common

META = {
    "id": "edge",
    "name": "Microsoft Edge (miễn phí)",
    "description": "Giọng Neural của Microsoft qua dịch vụ đọc của trình duyệt Edge. Không cần tài khoản, "
                   "có mốc thời gian chuẩn từng âm tiết. Thỉnh thoảng chập chờn, app sẽ tự thử lại.",
    "free": True,
    "timestamps": "native",
    "fields": [],
    "voices": [
        {"id": "vi-VN-HoaiMyNeural", "label": "Hoài My", "gender": "nữ"},
        {"id": "vi-VN-NamMinhNeural", "label": "Nam Minh", "gender": "nam"},
    ],
    "voice_field_hint": "",
}

DEFAULT_VOICE = "vi-VN-NamMinhNeural"
RETRIES = 7
# dịch vụ đôi khi giữ kết nối mà không gửi gì: không giới hạn thì cả lượt dựng treo mãi ở một câu (11/2026)
TIMEOUT_BASE, TIMEOUT_PER_CHAR = 20.0, 0.25


def rate_of(speed):
    """Tốc độ (1.0 = bình thường) -> chuỗi rate của edge-tts, ví dụ 0.96 -> '-4%'."""
    pct = int(round((float(speed) - 1.0) * 100))
    return "%+d%%" % pct


def signature(cfg, voice, speed):
    return "edge:%s:%s" % (voice or DEFAULT_VOICE, common.speed_str(speed))


async def _stream(text, voice, rate):
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    audio = bytearray()
    words = []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            words.append({"t": chunk["offset"] / 1e7, "d": chunk["duration"] / 1e7,
                          "w": chunk["text"]})
    if not audio:
        raise common.TTSError("Edge không trả về âm thanh")
    return bytes(audio), words


def synthesize(cfg, text, out_dir, voice, speed, log=None):
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        raise common.TTSError("Chưa cài thư viện edge-tts (pip install edge-tts).") from None
    voice = voice or DEFAULT_VOICE
    rate = rate_of(speed)
    audio, words, last = None, None, None
    for attempt in range(1, RETRIES + 1):
        try:
            audio, words = asyncio.run(asyncio.wait_for(_stream(text, voice, rate),
                                                        TIMEOUT_BASE + TIMEOUT_PER_CHAR * len(text)))
            break
        except Exception as exc:                               # noqa: BLE001
            last = exc
            if attempt < RETRIES:
                wait = 1.2 * attempt
                if log:
                    log("Edge đọc lỗi (lần %d/%d): %s; thử lại sau %.1fs"
                        % (attempt, RETRIES, type(exc).__name__, wait))
                time.sleep(wait)
    if audio is None:
        raise common.TTSError("Microsoft Edge đọc thất bại sau %d lần thử. Lỗi cuối: %s: %s"
                              % (RETRIES, type(last).__name__, last))
    if not words:
        # hiếm: có âm thanh nhưng không có WordBoundary -> ước lượng như các nhà cung cấp khác
        return common.finalize_estimated(out_dir, text, audio, signature(cfg, voice, speed))
    words = [{"t": round(w["t"], 6), "d": round(w["d"], 6), "w": common.clean_word(w["w"])}
             for w in words]
    return common.finalize(out_dir, text, audio, words, signature(cfg, voice, speed))
