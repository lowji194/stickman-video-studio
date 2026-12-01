# -*- coding: utf-8 -*-
"""
Claude tự phân tích cách đọc lời của dự án (không cần người dùng điền từ điển)
==============================================================================
Lời có từ tiếng Anh, tên riêng, chữ viết tắt, chữ lai… thì giọng tiếng Việt hay đọc lẫn Anh – Việt. Khi lời đã
chốt (lúc tạo hình) và trước khi đọc giọng, app gom các từ "không giống tiếng Việt" rồi nhờ Claude, đọc cả lời
để hiểu ngữ cảnh, viết cách người dẫn chuyện Việt sẽ đọc chúng ("Marketing" -> "ma két tinh"). Kết quả lưu
vào p["pronounce"] = {từ/cụm: cách đọc}; từ nào đã hỏi thì không hỏi lại (giữ nguyên thì lưu chính nó).

  candidates(texts, known)   từ cần hỏi (chưa có trong known)
  ensure(pid, texts)         hỏi Claude những từ mới, lưu vào dự án, trả p["pronounce"]; lỗi thì bỏ qua
                             (tts.pronounce vẫn còn từ điển có sẵn + đọc số)

Thứ tự ưu tiên khi đọc (settings.tts_run_cfg): từ điển người dùng > p["pronounce"] > từ điển có sẵn > đọc số.
"""
import re
import traceback
import unicodedata

from . import claude, store
from .settings import project_tts, provider_and_key
from tts import native_english
from tts.pronounce import _SPLIT

MAX_SAY_WORDS = 12

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "say": {"type": "string"}},
                "required": ["text", "say"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["items"],
    "additionalProperties": False,
}

SYSTEM = """You prepare narration for a Vietnamese text-to-speech voice. The voice reads Vietnamese well, but when a line contains English words, brand or character names, abbreviations or mixed tokens, it switches between English and Vietnamese pronunciation unpredictably. Your job: say how a natural young Vietnamese narrator (TikTok style) would pronounce each such word, written ONLY with Vietnamese syllables, so the voice reads it the Vietnamese way.

Rules:
- `say` is written in Vietnamese spelling with tone marks, syllables separated by spaces, every syllable a real Vietnamese syllable: "Marketing" -> "ma két tinh", "TikTok" -> "tích tóc", "logo" -> "lô gô", "view" -> "viu", "deadline" -> "đét lai", "AI" -> "ây ai", "KPI" -> "ca pê i", "pate" -> "pa tê", "Netflix" -> "nét phờ líc".
- Follow how Vietnamese people actually say the word in daily speech (loanwords keep their Vietnamese form: "pate" -> "pa tê", "video" -> "vi đê ô"); abbreviations are read the way Vietnamese say them ("CEO" -> "xi i ô", "ATM" -> "a tê mờ", "VTV" -> "vê tê vê").
- Use the context of the whole narration: the same letters can be Vietnamese in one place and English in another. If a listed word is actually Vietnamese, or the voice will already read it correctly, return it unchanged as `say`.
- `text` must be copied exactly as it appears in the narration (same capitalisation, without surrounding punctuation). Answer every word in the list. You may also add other words or multi-word names from the narration that a Vietnamese voice would misread (e.g. "Black Friday" -> "bờ lách phrai đây").
- Do not touch plain numbers, prices, times and percentages: the app reads them itself.
"""

# phụ âm đầu, cụm nguyên âm và âm cuối của âm tiết tiếng Việt (đã bỏ dấu)
_ONSET = r"(?:ngh|ng|gh|gi|kh|nh|ph|th|tr|ch|qu|[bcdghklmnprstvx])?"
_VOWELS = ("a e i o u y ai ao au ay eo eu ia ie iu oa oe oi oo ua ue ui uo uu uy ya ye ieu oai oao oay oeo uay "
           "uoi uou uya uye uyu yeu uyê").split()
_CODA = r"(?:ch|ng|nh|[cmnpt])?"
_SYLLABLE = re.compile(r"^%s(%s)%s$" % (_ONSET, "|".join(sorted(_VOWELS, key=len, reverse=True)), _CODA))


def _plain(s):
    s = s.lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def is_vietnamese(word):
    """Âm tiết viết đúng chính tả tiếng Việt (có dấu tiếng Việt hoặc ghép được theo luật âm tiết)."""
    if any(c in word.lower() for c in "ăâđêôơư") or any(unicodedata.category(c) == "Mn"
                                                        for c in unicodedata.normalize("NFD", word)):
        return True
    w = _plain(word)
    return w.isalpha() and bool(_SYLLABLE.match(w)) and not (word.isupper() and len(word) > 1)


def candidates(texts, known=()):
    """Các từ trong lời có chữ cái nhưng không phải âm tiết tiếng Việt (bỏ số thuần — app tự đọc số)."""
    known = set(known)
    out = []
    for text in texts:
        for tok in (text or "").split():
            core = _SPLIT.match(tok).group(2)
            if not core or not any(c.isalpha() for c in core) or core in known or core in out:
                continue
            if re.fullmatch(r"[\d.,]+(%|k|K|tr|đ|h\d*)?|\$[\d.,]+", core):
                continue
            if not all(is_vietnamese(part) for part in re.split(r"[-/]", core) if part):
                out.append(core)
    return out


def _clean_answer(items, texts):
    joined = " ".join(texts)
    out = {}
    for it in items or []:
        k, v = " ".join(str(it.get("text", "")).split()), " ".join(str(it.get("say", "")).split())
        if k and v and k in joined and len(v.split()) <= MAX_SAY_WORDS:
            out[k] = v
    return out


def ensure(pid, texts):
    """Nhờ Claude phân tích các từ mới trong lời của dự án pid. Trả từ điển của dự án (kể cả khi lỗi)."""
    p = store.load(pid)
    known = dict(p.get("pronounce") or {})
    if native_english(project_tts(p)["provider"]):
        return known                             # ElevenLabs tự đọc từ tiếng Anh: không cần Claude phiên âm
    texts = [t for t in texts if t and t.strip()]
    todo = candidates(texts, known)
    if not todo:
        return known
    try:
        provider, key = provider_and_key()
        msg = ("Narration (one line per scene):\n%s\n\nWords to check:\n%s"
               % ("\n".join(texts), "\n".join("- " + w for w in todo)))
        with claude.track(pid, "Phân tích cách đọc từ"):
            out = claude.structured([{"role": "user", "content": msg}], SYSTEM, SCHEMA, provider, key,
                                    purpose="Phân tích cách đọc từ")
        got = _clean_answer(out.get("items"), texts)
    except Exception:                                                # noqa: BLE001
        traceback.print_exc()                    # không chặn việc dựng: còn từ điển có sẵn
        return known
    for w in todo:
        got.setdefault(w, w)                     # Claude bỏ sót: coi như đọc được, không hỏi lại
    store.update(pid, lambda q: q.__setitem__("pronounce", dict(q.get("pronounce") or {}, **got)))
    return dict(known, **got)
