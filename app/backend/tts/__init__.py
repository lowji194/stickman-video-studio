# -*- coding: utf-8 -*-
"""
Giọng đọc nhiều nhà cung cấp (cắm-rút)
======================================
Mỗi nhà cung cấp là một module trong gói này với META (mô tả form cài đặt cho giao diện),
signature(cfg, voice, speed) và synthesize(cfg, text, out_dir, voice, speed, log=None).

API chung:
  PROVIDERS                       — danh sách META theo thứ tự hiển thị
  synthesize(pid, cfg, text, out_dir, voice, speed) -> dict voice.json
  signature(pid, cfg, voice, speed) -> chuỗi khoá cache
  test(pid, cfg, voice)            — đọc câu thử để “Kiểm tra kết nối”
  is_current(info, text, sig, cfg) — voice.json cũ còn dùng được cho lời này không

Lời được phiên âm trước khi gửi đi (pronounce.py: từ tiếng Anh, chữ viết tắt, chữ số -> cách đọc tiếng
Việt); cfg["lexicon"] là từ điển của người dùng + của dự án (Claude tự phân tích). voice.json vẫn theo lời gốc, thêm khoá "spoken".
Nhà cung cấp có synthesize_joint (ElevenLabs) đọc liền nhiều câu trong một lần gọi rồi cắt theo câu
(synthesize_all): giọng kể một mạch thay vì mỗi câu một tâm trạng. Nhà cung cấp khác vẫn đọc từng câu như cũ.
tone: thẻ cảm xúc của câu ("[excited] [laughs]") — chỉ chèn vào đầu lời gửi đi khi model đọc được thẻ
(supports_tags của nhà cung cấp, vd. ElevenLabs v3/v4); phụ đề không có thẻ.

voice.json (renderer phụ thuộc vào đúng cấu trúc này):
  {audio, duration, text, voice: <signature>, words: [{t, d, w}], subs: [[a, b, dòng]], spoken?}
"""
import copy
import os
import re
import threading
import tempfile

from . import azure, edge, elevenlabs, fpt, google, openai_tts, pronounce, saydi
from .common import TTSError, tighten

_MODULES = [edge, azure, elevenlabs, google, openai_tts, fpt, saydi]
_BY_ID = {m.META["id"]: m for m in _MODULES}
# số câu đọc cùng lúc tối đa của nhà cung cấp có giới hạn (MAX_CONCURRENCY), dùng chung cho cả app
_SLOTS = {m.META["id"]: threading.BoundedSemaphore(m.MAX_CONCURRENCY) for m in _MODULES
          if getattr(m, "MAX_CONCURRENCY", None)}

PROVIDERS = [m.META for m in _MODULES]
DEFAULT_PROVIDER = "edge"
TEST_TEXT = "Xin chào, đây là giọng đọc thử."

__all__ = ["PROVIDERS", "DEFAULT_PROVIDER", "TTSError", "synthesize", "signature", "test",
           "get_provider", "providers", "is_current", "joint", "synthesize_all", "native_english"]


def providers():
    """Bản sao PROVIDERS để server trả về cho giao diện (không lộ đối tượng gốc)."""
    return copy.deepcopy(PROVIDERS)


def get_provider(provider_id):
    m = _BY_ID.get(provider_id or DEFAULT_PROVIDER)
    if m is None:
        raise TTSError("Không có nhà cung cấp giọng đọc “%s”. Chọn một trong: %s"
                       % (provider_id, ", ".join(_BY_ID)))
    return m


def _clean_cfg(m, cfg):
    """Điền giá trị mặc định của các trường còn trống."""
    out = dict(cfg or {})
    for f in m.META.get("fields", []):
        v = out.get(f["key"])
        if (v is None or (isinstance(v, str) and not v.strip())) and f.get("default"):
            out[f["key"]] = f["default"]
    return out


def _default_voice(m, voice):
    if voice:
        return voice.strip()
    vs = m.META.get("voices") or []
    return getattr(m, "DEFAULT_VOICE", None) or (vs[0]["id"] if vs else "")


def signature(provider_id, cfg, voice, speed=1.0):
    """Chuỗi khoá cache: đổi nhà cung cấp / giọng / model / tốc độ thì phải đọc lại."""
    m = get_provider(provider_id)
    return m.signature(_clean_cfg(m, cfg), _default_voice(m, voice), float(speed or 1.0))


_TAG = re.compile(r"\[[A-Za-z][A-Za-z ,'-]{0,38}\]")


def clean_tags(tone):
    """Tối đa 2 thẻ cảm xúc hợp lệ "[...]" (tiếng Anh, chữ thường) trong chuỗi `tone`, cách nhau một dấu cách."""
    return " ".join(t.lower() for t in _TAG.findall(str(tone or ""))[:2])


def tags(provider_id, cfg, tone):
    """Các thẻ cảm xúc hợp lệ trong `tone` nếu model của nhà cung cấp đọc được thẻ, không thì ""."""
    m = _BY_ID.get(provider_id)
    if not tone or m is None or not getattr(m, "supports_tags", lambda c: False)(_clean_cfg(m, cfg)):
        return ""
    return clean_tags(tone)


def native_english(provider_id):
    """Giọng tự đọc đúng từ tiếng Anh trong câu tiếng Việt (ElevenLabs): không phiên âm từ tiếng Anh."""
    return bool(getattr(_BY_ID.get(provider_id), "NATIVE_ENGLISH", False))


def _said(provider_id, cfg, text, tone):
    said, groups = pronounce.spoken(text, (cfg or {}).get("lexicon"), english=not native_english(provider_id))
    t = tags(provider_id, cfg, tone)
    return (t + " " + said if t else said), groups


def synthesize(provider_id, provider_cfg, text, out_dir, voice=None, speed=1.0, log=None, tone=""):
    """Đọc text, ghi out_dir/voice.mp3 + out_dir/voice.json, trả dict của voice.json."""
    m = get_provider(provider_id)
    text = (text or "").strip()
    if not text:
        raise TTSError("Lời đọc đang trống, không có gì để đọc.")
    try:
        speed = float(speed or 1.0)
    except (TypeError, ValueError):
        raise TTSError("Tốc độ đọc không hợp lệ: %r" % (speed,)) from None
    if not 0.25 <= speed <= 4.0:
        raise TTSError("Tốc độ đọc phải nằm trong khoảng 0.25 – 4.0 (đang là %g)." % speed)
    os.makedirs(out_dir, exist_ok=True)
    said, groups = _said(provider_id, provider_cfg, text, tone)
    try:
        slot = _SLOTS.get(m.META["id"])
        if slot:
            with slot:
                info = m.synthesize(_clean_cfg(m, provider_cfg), said, out_dir, _default_voice(m, voice),
                                    speed, log=log)
        else:
            info = m.synthesize(_clean_cfg(m, provider_cfg), said, out_dir, _default_voice(m, voice),
                                speed, log=log)
        if said != text:
            info = pronounce.restore(info, text, groups)
        # bỏ thời gian chết: video ngắn cần câu nọ nối câu kia
        return tighten(info)
    except TTSError:
        raise
    except Exception as exc:                                   # noqa: BLE001
        raise TTSError("%s đọc thất bại: %s: %s" % (m.META["name"], type(exc).__name__, exc)) from exc


def joint(provider_id):
    """Nhà cung cấp đọc liền cả bài rồi cắt theo câu (ElevenLabs)."""
    m = _BY_ID.get(provider_id)
    return m is not None and hasattr(m, "synthesize_joint")


def synthesize_all(provider_id, provider_cfg, items, todo, voice=None, speed=1.0, log=None):
    """Đọc liền các câu `todo` (chỉ số trong items) của nhà cung cấp joint(): items = [(lời, out_dir, tone)] theo
    thứ tự cả video. Câu cần đọc liên tiếp gom thành khối (tối đa JOINT_MAX_CHARS ký tự), kèm lời ngay trước /
    sau khối làm ngữ cảnh; khối cắt hỏng thì đọc từng câu. Ghi voice.mp3 + voice.json của từng câu như synthesize."""
    m = get_provider(provider_id)
    cfg = _clean_cfg(m, provider_cfg)
    voice, speed = _default_voice(m, voice), float(speed or 1.0)
    said = {}
    for i in todo:
        text = (items[i][0] or "").strip()
        if text:
            said[i] = _said(provider_id, provider_cfg, text, items[i][2])
    limit = getattr(m, "JOINT_MAX_CHARS", 2500)
    blocks, cur = [], []
    for i in sorted(said):
        if cur and (i != cur[-1] + 1 or sum(len(said[k][0]) + 1 for k in cur) + len(said[i][0]) > limit):
            blocks.append(cur)
            cur = []
        cur.append(i)
    if cur:
        blocks.append(cur)

    def context(i):
        if not 0 <= i < len(items):
            return ""
        return _said(provider_id, provider_cfg, (items[i][0] or "").strip(), "")[0]

    def finish(i, info):
        text = items[i][0].strip()
        if said[i][0] != text:
            info = pronounce.restore(info, text, said[i][1])
        return tighten(info)

    def run(block):
        slot = _SLOTS.get(m.META["id"])
        try:
            if slot:
                slot.acquire()
            try:
                infos = m.synthesize_joint(cfg, [said[i][0] for i in block], [items[i][1] for i in block],
                                           voice, speed, context(block[0] - 1), context(block[-1] + 1))
            finally:
                if slot:
                    slot.release()
            for i, info in zip(block, infos):
                finish(i, info)
        except TTSError:
            for i in block:                   # khối hỏng (vd. mốc không khớp lời): đọc từng câu; hết hạn mức thì
                                              # câu đầu báo lỗi ngay
                synthesize(provider_id, provider_cfg, items[i][0], items[i][1], voice, speed, log, items[i][2])
        except Exception as exc:                              # noqa: BLE001
            raise TTSError("%s đọc thất bại: %s: %s" % (m.META["name"], type(exc).__name__, exc)) from exc

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, min(len(blocks), 3))) as ex:
        list(ex.map(run, blocks))


def is_current(info, text, sig, cfg=None, tone=""):
    """voice.json `info` đọc đúng lời `text` bằng giọng `sig` với cách phiên âm và thẻ cảm xúc hiện tại (đổi từ
    điển, đổi thẻ, hoặc voice.json từ trước khi có phiên âm mà lời có từ cần đổi -> phải đọc lại)."""
    if not info or info.get("text") != text or info.get("voice") != sig:
        return False
    provider_id = sig.split(":", 1)[0]
    return info.get("spoken", text) == _said(provider_id, cfg, text, tone)[0]


def test(provider_id, cfg, voice=None, text=None):
    """Đọc thử một câu ngắn (mặc định TEST_TEXT) để kiểm tra key / giọng / cách đọc.
    Lỗi -> TTSError với thông điệp dễ hiểu."""
    d = tempfile.mkdtemp(prefix="tts-test-")
    info = synthesize(provider_id, cfg, (text or "").strip()[:300] or TEST_TEXT, d, voice, 1.0)
    if not os.path.exists(info["audio"]) or os.path.getsize(info["audio"]) == 0:
        raise TTSError("Nhà cung cấp không trả về âm thanh.")
    return {"ok": True, "duration": info["duration"], "audio_path": info["audio"]}
