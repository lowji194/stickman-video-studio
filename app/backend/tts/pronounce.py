# -*- coding: utf-8 -*-
"""
Phiên âm lời đọc trước khi gửi sang TTS
=======================================
Giọng tiếng Việt (nhất là các giọng đọc song ngữ) gặp từ tiếng Anh, chữ viết tắt hay chữ số thì lúc
đọc kiểu Anh, lúc đọc kiểu Việt, nghe lẫn lộn. Ở đây đổi từng âm tiết sang cách đọc tiếng Việt
("Marketing" -> "ma két tinh", "1.000" -> "một nghìn", "AI" -> "ây ai") rồi mới gửi đi. Phụ đề vẫn giữ
chữ gốc: restore() gộp mốc thời gian của bản phiên âm về đúng từng từ của lời gốc.

  spoken(text, user)       -> (lời gửi TTS, nhóm [(số từ gốc, số âm tiết phát ra)])
  restore(info, text, g)   -> voice.json với text/words/subs theo lời gốc (thêm khoá "spoken")
  parse_lexicon(s) / format_lexicon(d)   dạng "từ = cách đọc" mỗi dòng cho trang Cài đặt

Từ điển truyền vào (`user`: từ điển người dùng trong config.json tts.lexicon gộp với cách đọc Claude tự phân tích
cho dự án, xem core/pronounce_ai.py) được ưu tiên hơn từ điển có sẵn; khoá có thể là cụm nhiều từ. Khoá viết thường khớp
mọi kiểu hoa/thường; khoá có chữ hoa chỉ khớp đúng như vậy (để "AI" không đụng vào chữ "ai").
"""
import os
import re

# từ tiếng Anh hay gặp trong lời đọc -> cách người Việt đọc (khoá viết thường: khớp mọi kiểu hoa/thường)
WORDS = {
    # mạng xã hội, ứng dụng
    "tiktok": "tích tóc", "tiktoker": "tích tóc cơ", "facebook": "phây búc", "fanpage": "phan pết",
    "youtube": "du túp", "youtuber": "du túp bơ", "google": "gu gồ", "zalo": "da lô", "shopee": "sô pi",
    "lazada": "la da đa", "instagram": "in ta gam", "netflix": "nét phờ lích", "iphone": "ai phôn",
    "android": "an đờ roi", "zoom": "dum", "excel": "ếch xeo", "powerpoint": "pao ơ poi",
    "chatgpt": "chát gi pi ti", "gpt": "gi pi ti", "grab": "gờ ráp", "bitcoin": "bít coi",
    "app": "áp", "online": "on lai", "offline": "óp lai", "internet": "in tơ nét", "website": "oép sai",
    "web": "oép", "link": "linh", "wifi": "wai phai", "email": "i meo", "mail": "meo", "inbox": "in bóc",
    "password": "pát uốt", "laptop": "láp tóp", "smartphone": "xờ mát phôn", "camera": "ca me ra",
    "video": "vi đê ô", "clip": "cờ líp", "livestream": "lai trim", "live": "lai", "stream": "trim",
    "streamer": "trim mơ", "podcast": "pót cát", "game": "gêm", "gamer": "gêm mơ", "level": "le vồ",
    "file": "phai", "slide": "xờ lai", "copy": "cóp pi", "paste": "pết", "edit": "e đít",
    "editor": "e đi tơ", "render": "ren đơ", "template": "tem pờ lết", "code": "cốt", "coder": "cốt đơ",
    "bug": "bắc", "test": "tét", "tester": "tét tơ", "data": "đa ta", "robot": "rô bốt",
    "hacker": "hác cơ", "spam": "xờ pam", "scam": "xờ cam", "meme": "mim", "emoji": "i mô gi",
    "sticker": "xờ tích cơ", "selfie": "xeo phi",
    # mạng xã hội, nội dung
    "view": "viu", "views": "viu", "like": "lai", "likes": "lai", "share": "se", "comment": "com men",
    "follow": "phô lô", "follower": "phô lô ơ", "followers": "phô lô ơ", "trend": "tren",
    "trending": "tren đinh", "viral": "vai rồ", "content": "con ten", "creator": "cờ ri ây tơ",
    "hashtag": "hát tác", "tag": "tác", "caption": "cáp sần", "post": "pốt", "story": "xờ to ri",
    "reels": "rin", "idol": "ai đồ", "fan": "phan", "crush": "cờ rớt", "drama": "đờ ra ma",
    "show": "sô", "talkshow": "tóc sô", "admin": "át min", "group": "gờ rúp", "page": "pết",
    # công sở, kinh doanh
    "marketing": "ma két tinh", "marketer": "ma két tơ", "sale": "sêu", "sales": "sêu",
    "brand": "bren", "branding": "bren đinh", "logo": "lô gô", "banner": "ban nơ", "poster": "pốt tơ",
    "design": "đi dai", "designer": "đi dai nơ", "deadline": "đét lai", "meeting": "mít tinh",
    "team": "tim", "teamwork": "tim uốc", "leader": "li đơ", "boss": "bót", "manager": "ma na giơ",
    "startup": "xờ tát ắp", "freelancer": "phri lan xơ", "freelance": "phri lan", "part-time": "pát tai",
    "full-time": "phun tai", "office": "óp phít", "check": "chéc", "checklist": "chéc lít",
    "feedback": "phít bách", "target": "ta gét", "insight": "in sai", "campaign": "cam pên",
    "agency": "ê gien xi", "client": "cờ lai ần", "seeding": "xi đinh", "budget": "bát gét",
    "bonus": "bô nớt", "shop": "sốp", "ship": "síp", "shipper": "síp pơ", "order": "o đơ",
    "voucher": "vau chơ", "deal": "đin", "combo": "com bô", "size": "sai", "style": "xờ tai",
    "fashion": "phát sần", "cash": "két", "cashback": "két béc", "visa": "vi da", "card": "các",
    "credit": "cờ re đít", "crypto": "cờ ríp tô", "coin": "coi", "trader": "trây đơ", "trading": "trây đinh",
    "fomo": "phô mô", "showroom": "sô rum", "spa": "xờ pa",
    # đời sống
    "ok": "ô kê", "okay": "ô kê", "pate": "pa tê", "pizza": "pi da", "burger": "bơ gơ", "cookie": "cúc ki",
    "party": "pát ti", "chill": "chiu", "vibe": "vai", "mood": "mút", "cool": "cun", "wow": "oao",
    "sorry": "so ri", "hello": "hê lô", "bye": "bai", "baby": "bê bi", "happy": "háp pi", "gym": "dim",
    "yoga": "dô ga", "fitness": "phít nét", "diet": "đai ét", "healthy": "heo thi", "golf": "gôn",
    "tennis": "ten nít", "pickleball": "pích cồ bon", "taxi": "tắc xi", "bus": "buýt", "selfies": "xeo phi",
    "pop": "póp", "pug": "pắc", "shiba": "si ba", "walter": "oan tơ",
    # chữ viết tắt (khoá viết hoa: chỉ khớp đúng chữ hoa)
    "AI": "ây ai", "OK": "ô kê", "KPI": "ca pê i", "CEO": "xi i ô", "HR": "ếch a", "IT": "ai ti",
    "PR": "pi a", "SEO": "xeo", "TV": "ti vi", "VIP": "víp", "MC": "em xi", "DJ": "đi giây",
    "USB": "u ét bê", "USD": "đô la", "VND": "việt nam đồng", "CV": "xê vê",
}

# đọc từng chữ cái của chữ viết tắt không có trong từ điển ("ATM" -> "a tê mờ")
LETTERS = {
    "A": "a", "B": "bê", "C": "xê", "D": "đê", "E": "e", "F": "ép", "G": "giê", "H": "hát", "I": "i",
    "J": "giây", "K": "ca", "L": "lờ", "M": "mờ", "N": "nờ", "O": "ô", "P": "pê", "Q": "quy", "R": "rờ",
    "S": "ét", "T": "tê", "U": "u", "V": "vê", "W": "vê kép", "X": "ích", "Y": "i", "Z": "dét",
}

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
# hậu tố đơn vị dính liền chữ số: "50%", "50k", "6tr", "0đ"
UNITS = {"%": "phần trăm", "k": "nghìn", "K": "nghìn", "tr": "triệu", "đ": "đồng", "$": "đô"}

_EDGE = r"\s，。！？；：、,.!?;:…—\-–·\"'”“‘’（）()《》【】\[\]«»"
_SPLIT = re.compile(r"^([%s]*)(.*?)([%s]*)$" % (_EDGE, _EDGE), re.S)
_NUM = re.compile(r"^(\$?)(\d{1,3}(?:\.\d{3})+|\d+)(?:[,.](\d+))?(%|k|K|tr|đ|\$)?$")
_TIME = re.compile(r"^(\d{1,2})(?:h|:)(\d{2})?$")
# ngày tháng: "11/11", "30/4/1975", "10/2026" (tháng/năm); Google đọc "11/11" thành "mười một phần mười một"
_DATE = re.compile(r"^(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?$")
_MONTH_YEAR = re.compile(r"^(\d{1,2})[/-](\d{4})$")


def _month(m):
    return "tư" if m == 4 else read_int(m)


def read_date(core):
    m = _DATE.match(core)
    if m and 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12:
        out = "%s tháng %s" % (read_int(int(m.group(1))), _month(int(m.group(2))))
        return out + (" năm " + read_int(int(m.group(3))) if m.group(3) else "")
    m = _MONTH_YEAR.match(core)
    if m and 1 <= int(m.group(1)) <= 12:
        return "tháng %s năm %s" % (_month(int(m.group(1))), read_int(int(m.group(2))))
    return None


# --------------------------------------------------------------- số -> chữ
def _three(n, full):
    """Đọc 0–999. full: nhóm đứng sau nhóm khác nên đọc đủ "không trăm", "linh"."""
    h, t, u = n // 100, n // 10 % 10, n % 10
    out = []
    if h or full:
        out += [DIGITS[h], "trăm"]
    if t == 0:
        if u:
            out += (["linh"] if out else []) + [DIGITS[u]]
    elif t == 1:
        out += ["mười"] + ([("lăm" if u == 5 else DIGITS[u])] if u else [])
    else:
        out += [DIGITS[t], "mươi"] + ([{1: "mốt", 4: "tư", 5: "lăm"}.get(u, DIGITS[u])] if u else [])
    return out


def read_int(n):
    """Số nguyên -> chữ tiếng Việt: 1005 -> "một nghìn không trăm linh năm"."""
    if n == 0:
        return "không"
    if n >= 10 ** 9:
        head, rest = read_int(n // 10 ** 9) + " tỷ", n % 10 ** 9
        return head + (" " + _below_billion(rest, True) if rest else "")
    return _below_billion(n, False)


def _below_billion(n, full):
    out = []
    for value, unit in ((n // 10 ** 6, "triệu"), (n // 1000 % 1000, "nghìn"), (n % 1000, "")):
        if value:
            out += _three(value, full or bool(out)) + ([unit] if unit else [])
    return " ".join(out)


def _digits_one_by_one(s):
    return " ".join(DIGITS[int(c)] for c in s)


def read_number(core, prev=""):
    """Một từ toàn số (có thể kèm đơn vị dính liền) -> chữ; không phải số thì None."""
    date = read_date(core)
    if date:
        return date[len("tháng "):] if prev == "tháng" and date.startswith("tháng ") else date
    m = _TIME.match(core)
    if m and int(m.group(1)) < 25:
        out = read_int(int(m.group(1))) + " giờ"
        if m.group(2) and int(m.group(2)):
            out += " " + read_int(int(m.group(2)))
        return out
    m = _NUM.match(core)
    if not m:
        return None
    dollar, whole, dec, unit = m.groups()
    digits = whole.replace(".", "")
    # "2.5" (một dấu chấm, không đủ 3 chữ số sau) là số thập phân kiểu Anh
    if dec is None and "." in core and not re.search(r"\.\d{3}$", core):
        return None
    if len(digits) > 1 and digits.startswith("0") or len(digits) > 15:
        out = _digits_one_by_one(digits)       # số điện thoại, mã số: đọc từng chữ số
    elif prev == "thứ" and digits in ("1", "4") and not dec and not unit:
        out = {"1": "nhất", "4": "tư"}[digits]
    else:
        out = read_int(int(digits))
    if dec:
        out += " phẩy " + (_digits_one_by_one(dec) if dec.startswith("0") else read_int(int(dec)))
    if unit:
        out += " " + UNITS[unit]
    if dollar:
        out += " đô"
    return out


# --------------------------------------------------------------- phiên âm
def _match(core, user, english=True):
    """Cách đọc của một từ (đã bỏ dấu câu bao quanh), hoặc None nếu giữ nguyên."""
    for table in ((user, WORDS) if english else (user,)):
        if not table:
            continue
        if core in table:
            return table[core]
        low = core.lower()
        if low != core and low in table:
            return table[low]
    return None


def spoken(text, user=None, max_letters=5, english=True):
    """Đổi lời đọc sang cách đọc tiếng Việt. Trả (lời gửi TTS, nhóm) với nhóm = [(số từ gốc, số âm tiết phát ra)]
    theo thứ tự (một từ gốc, hoặc một cụm nhiều từ như "Black Friday", ứng với một đoạn của lời gửi đi).
    english=False: giọng tự đọc được tiếng Anh (ElevenLabs) — giữ nguyên từ tiếng Anh và chữ viết tắt, chỉ đổi
    số / ngày tháng và từ điển người dùng.

    Dấu câu bao quanh được giữ để TTS vẫn ngắt nghỉ đúng chỗ.
    """
    user = _normalize_user(user)
    longest = max([len(k.split()) for k in list(user) + (list(WORDS) if english else [])] + [1])
    toks = [_SPLIT.match(t).groups() for t in text.split()]
    out, groups, prev, i = [], [], "", 0
    while i < len(toks):
        lead, core, trail = toks[i]
        say, n = None, 1
        # cụm nhiều từ trước (dài nhất trước), chỉ khi bên trong cụm không có dấu câu
        for m in range(min(longest, len(toks) - i), 1, -1):
            part = toks[i:i + m]
            if any(t[2] for t in part[:-1]) or any(t[0] for t in part[1:]) or not all(t[1] for t in part):
                continue
            say = _match(" ".join(t[1] for t in part), user, english)
            if say:
                n, trail = m, part[-1][2]
                break
        if say is None and core:
            say = _match(core, user, english)
            if say is None:
                say = read_number(core, prev)
            if say is None and english and core.isascii() and core.isupper() and 2 <= len(core) <= max_letters \
                    and core.isalpha():
                say = " ".join(LETTERS[c] for c in core)
        if say:
            say = " ".join(say.split())
            if not out or out[-1][-1:] in ".!?…":          # đầu câu: viết hoa như lời gốc
                say = say[0].upper() + say[1:]
            out.append(lead + say + trail)
            groups.append((n, len(say.split())))
        else:
            out.append(lead + core + trail)
            groups.append((1, 1))
        prev = toks[i + n - 1][1].lower()
        i += n
    return " ".join(out), groups


def _normalize_user(user):
    """Từ điển người dùng: bỏ khoá/giá trị rỗng; khoá toàn chữ thường thì so không phân biệt hoa thường."""
    out = {}
    for k, v in (user or {}).items():
        k, v = str(k).strip(), " ".join(str(v).split())
        if k and v:
            out[k] = v
    return out


# --------------------------------------------------------------- gộp mốc thời gian về lời gốc
def restore(info, text, groups):
    """voice.json của bản phiên âm -> voice.json theo lời gốc: mỗi nhóm từ gốc lấy từ đầu tới hết âm tiết cuối
    của phần phiên âm tương ứng (cụm nhiều từ thì chia theo độ dài chữ). Số âm tiết không khớp (TTS tách từ
    khác) thì ước lượng lại từ khoảng lặng."""
    from . import common
    words = info.get("words") or []
    toks = common.tokens(text)
    if len(words) == sum(s for _, s in groups) and len(toks) == sum(o for o, _ in groups):
        merged, i, k = [], 0, 0
        for n_orig, n_said in groups:
            span = words[i:i + n_said]
            i += n_said
            a, b = span[0]["t"], max(w["t"] + w["d"] for w in span)
            part = toks[k:k + n_orig]
            k += n_orig
            weights = [len(common.clean_word(t)) + 1 for t in part]
            t = a
            for tok, w in zip(part, weights):
                d = (b - a) * w / sum(weights)
                merged.append({"t": round(t, 3), "d": round(max(d, 0.01), 3), "w": common.clean_word(tok)})
                t += d
    else:
        duration, silences = common.probe_audio(info["audio"])
        merged = common.estimate_words(text, duration, silences)
    new = common.finalize(os.path.dirname(info["audio"]), text, None, merged, info["voice"], audio_path=info["audio"])
    new["spoken"] = info.get("text", "")
    return common.write_info(new)


# --------------------------------------------------------------- trang Cài đặt
def parse_lexicon(s):
    """Văn bản "từ = cách đọc" mỗi dòng (dòng trống, dòng bắt đầu bằng # bị bỏ qua) -> dict."""
    out = {}
    for line in (s or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), " ".join(v.split())
        if k and v:
            out[k] = v
    return out


def format_lexicon(d):
    return "\n".join("%s = %s" % (k, v) for k, v in (d or {}).items())
