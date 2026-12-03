# -*- coding: utf-8 -*-
"""
Lớp phủ cố định của mỗi khung hình
=================================
  * header   —— dòng tên series ở đỉnh khung (vd. "Chuyện của Minh • Phần 1")
  * captions —— phụ đề karaoke: hiện từng chữ đúng lúc giọng đọc nói tới,
                từ khoá (shot["keywords"]) tô màu nhấn + gạch chân tay

Phụ đề vẽ thẳng vào khung hình (không dùng ASS) để chữ có dấu tiếng Việt
hiển thị đúng font và để gạch chân chạy cùng nhịp với chữ.
"""
import os
import re
import unicodedata

from PIL import Image, ImageFont

_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "assets", "fonts")
CAPTION_FONT = os.path.join(_FONT_DIR, "BeVietnamPro-SemiBold.ttf")
HEADER_FONT = os.path.join(_FONT_DIR, "BeVietnamPro-Regular.ttf")

_PUNCT = r"[\s,.!?;:…\"'“”‘’()\-–—]"
_cache = {}


def _font(path, size):
    key = (path, int(size))
    if key not in _cache:
        _cache[key] = ImageFont.truetype(path, int(size))
    return _cache[key]


def _norm(s):
    return unicodedata.normalize("NFC", re.sub(_PUNCT, "", s)).lower()


# Cụm phụ đề tự chia (khi kịch bản không có "captions"): ưu tiên ngắt TRƯỚC từ nối / giới từ,
# không ngắt giữa số đọc thành chữ hay giữa một từ khoá.
BREAK_BEFORE = set("và nhưng mà thì là để vì nên rồi khi của cho với ở trong từ đến tới sau trước còn "
                   "hay hoặc nếu chứ bởi do lúc thế xong giờ ai mình bạn".split())
NUM_WORDS = set("không một hai ba bốn năm sáu bảy tám chín mười mươi mốt lăm tư linh lẻ trăm nghìn "
                "ngàn triệu tỷ tỉ rưỡi phần".split())
# từ chỉ loại / lượng: luôn đi với danh từ phía sau -> ngắt TRƯỚC nó được, ngắt SAU nó thì không
NOUN_LEAD = set("ly cái con chiếc cốc tách bát đôi bộ cuốn quyển tờ gói hộp chai những các mỗi từng mấy "
                "vài nhiều ít người đơn món".split())
CAPTION_MIN, CAPTION_MAX, CAPTION_IDEAL = 2, 7, 5


def _bare(tok):
    return re.sub(_PUNCT, "", unicodedata.normalize("NFC", tok)).lower()


def _auto_sizes(tokens, kw_spans):
    """Chia token thành cụm theo nghĩa (dự phòng): ngắt ở dấu câu; còn lại chọn điểm ngắt có điểm cao nhất."""
    inside_kw = set()
    for a, b in kw_spans:                      # không ngắt giữa a..b-1
        inside_kw.update(range(a + 1, b))
    sizes, s, n = [], 0, len(tokens)
    while s < n:
        punct = next((e for e in range(s + 1, min(n, s + CAPTION_MAX) + 1)
                      if re.search(r"[,.!?;:…]$", tokens[e - 1])), None)
        if punct is not None and (punct - s >= CAPTION_MIN or punct == n):
            sizes.append(punct - s)
            s = punct
            continue
        if n - s <= CAPTION_MAX:
            sizes.append(n - s)
            break
        best, best_score = None, None
        for e in range(s + CAPTION_MIN + 1, min(n - 1, s + CAPTION_MAX) + 1):
            nxt, prev = _bare(tokens[e]), _bare(tokens[e - 1])
            score = -abs((e - s) - CAPTION_IDEAL) * 0.6
            if nxt in BREAK_BEFORE:
                score += 3
            elif nxt in NOUN_LEAD:
                score += 2
            if prev in NOUN_LEAD:
                score -= 6
            if prev in NUM_WORDS and nxt in NUM_WORDS:
                score -= 8
            if e in inside_kw:
                score -= 8
            if n - e < CAPTION_MIN:
                score -= 4
            if best_score is None or score > best_score:
                best, best_score = e, score
        sizes.append(best - s)
        s = best
    return sizes


def build_captions(voice_info, keywords=(), lines=None):
    """Từ voice.json -> danh sách cụm phụ đề [{start, words:[{t, text, key}]}].

    lines: cụm phụ đề Claude chia sẵn theo nghĩa (shot["captions"]); chỉ dùng khi ghép lại khớp
    đúng lời đọc, không thì tự chia (_auto_sizes)."""
    words = voice_info.get("words", [])
    text = unicodedata.normalize("NFC", voice_info.get("text", ""))
    tokens = text.split()
    # edge-tts trả từng âm tiết, không kèm dấu câu; nếu số lượng khớp với văn bản
    # gốc thì lấy token gốc để hiển thị được cả dấu phẩy, dấu chấm
    if len(tokens) != len(words):
        tokens = [w["w"] for w in words]

    keys, spans = set(), []
    normed = [_norm(t) for t in tokens]
    for kw in keywords:
        kt = [_norm(k) for k in kw.split() if _norm(k)]
        for i in range(len(normed) - len(kt) + 1):
            if kt and normed[i:i + len(kt)] == kt:
                keys.update(range(i, i + len(kt)))
                spans.append((i, i + len(kt)))

    sizes = None
    if lines:
        given = [unicodedata.normalize("NFC", ln).split() for ln in lines]
        if [_bare(t) for ln in given for t in ln] == [_bare(t) for t in tokens]:
            sizes = [len(ln) for ln in given if ln]
    if sizes is None:
        sizes = _auto_sizes(tokens, spans)

    chunks, i = [], 0
    for size in sizes:
        chunk = [{"t": words[k]["t"], "text": tokens[k], "key": k in keys} for k in range(i, i + size)]
        if chunk:
            chunks.append(chunk)
        i += size
    return [{"start": c[0]["t"], "words": c} for c in chunks]


def draw_captions(draw, captions, t, scale, theme, y=1470, size=66, lead=0.04, max_w=960, center_x=540):
    if not captions:
        return
    active = None
    for c in captions:
        if c["start"] <= t + lead:
            active = c
    if active is None:
        return
    font = _font(CAPTION_FONT, size * scale)
    space = font.getlength(" ")
    widths = [font.getlength(w["text"]) for w in active["words"]]
    total = sum(widths) + space * (len(widths) - 1)
    if total > max_w * scale:                      # cụm quá dài thì thu nhỏ chữ
        k = max_w * scale / total
        font = _font(CAPTION_FONT, size * scale * k)
        space *= k
        widths = [w * k for w in widths]
        total = max_w * scale
    x = center_x * scale - total / 2.0
    ink, accent = theme["ink"], theme["accent"]
    for w, wd in zip(active["words"], widths):
        if w["t"] <= t + lead:
            col = accent if w["key"] else ink
            # chữ mới: hiện dần trong 0.12s và trồi lên 10px, không bật ra đột ngột
            a = min(1.0, (t + lead - w["t"]) / 0.12)
            a = 1 - (1 - a) ** 2
            col = tuple(int(b + (f - b) * a) for f, b in zip(col, theme["bg"]))
            dy = (1 - a) * 10 * scale
            draw.text((x, y * scale + dy), w["text"], font=font, fill=col, anchor="ls")
            if w["key"]:
                # gạch chân chạy ra trong 0.25s kể từ lúc chữ xuất hiện
                k = min(1.0, max(0.0, (t + lead - w["t"]) / 0.25))
                bare = font.getlength(re.sub(r"[,.!?;:…]+$", "", w["text"]))
                uy = (y + 14) * scale
                draw.line([(x, uy), (x + bare * k, uy + 2 * scale)], fill=accent,
                          width=max(1, int(4 * scale)))
        x += wd + space


_logo_cache = {}


WM_CLEAR = 14                  # px (khung 1080): logo lùi khỏi nội dung chừng này, như nội dung có tấm nền che logo


def knockout(logo, frame, x, y, bg, clear):
    """Logo (RGBA) đặt ở (x, y) trên khung đã vẽ xong nội dung: chỗ nào trong ô logo đã có nội dung (khác màu nền)
    — kể cả dải `clear` px quanh nội dung — thì khoét logo đi. Nội dung luôn đè lên logo, logo không lộ giữa các
    nét chữ."""
    from PIL import ImageChops, ImageFilter
    r = int(clear)
    box = (x - r, y - r, x + logo.width + r, y + logo.height + r)
    region = frame.convert("RGB").crop(box)                     # ngoài khung: đen -> coi như nội dung, vô hại
    diff = ImageChops.difference(region, Image.new("RGB", region.size, tuple(bg)[:3])).convert("L")
    used = diff.point(lambda v: 255 if v > 10 else 0)
    if not used.getbbox():
        return logo
    if r > 0:                                                    # nở vùng nội dung r px: làm trên ảnh nhỏ 4 lần
        q = 4
        small = used.resize((max(1, -(-used.width // q)), max(1, -(-used.height // q))), Image.BOX)
        small = small.point(lambda v: 255 if v else 0).filter(ImageFilter.MaxFilter(2 * (-(-r // q)) + 1))
        used = small.resize((small.width * q, small.height * q), Image.NEAREST)
    used = used.crop((r, r, r + logo.width, r + logo.height))
    a0 = logo.getchannel("A")
    a1 = ImageChops.multiply(a0, ImageChops.invert(used))
    # còn ít logo (mẩu vụn cạnh chữ) thì mờ dần cả logo: còn < 60 % là ẩn hẳn, > 95 % giữ nguyên phần còn lại
    total = sum(i * n for i, n in enumerate(a0.histogram())) or 1
    kept = sum(i * n for i, n in enumerate(a1.histogram())) / float(total)
    k = max(0.0, min(1.0, (kept - 0.6) / 0.35))
    if k < 1.0:
        a1 = a1.point(lambda v: int(v * k))
    out = logo.copy()
    out.putalpha(a1)
    return out


def draw_watermark(img, path, scale, bg, size=60, margin=48, y=304):
    """Logo đóng dấu góc trên bên phải. Gọi SAU CÙNG (khi khung đã đủ nội dung): logo chỉ hiện ở chỗ trống,
    hình / chữ / phụ đề trong ô logo luôn đè lên nó (knockout)."""
    if not path:
        return
    key = (path, scale, size)
    lg = _logo_cache.get(key)
    if lg is None:
        src = Image.open(path).convert("RGBA")
        h = int(size * scale)
        lg = src.resize((max(1, int(src.width * h / src.height)), h), Image.LANCZOS)
        _logo_cache[key] = lg
    x, yy = int(img.width - margin * scale - lg.width), int(y * scale)
    lg = knockout(lg, img, x, yy, bg, WM_CLEAR * scale)
    img.paste(lg, (x, yy), lg)


def draw_header(draw, text, scale, theme, y=78, size=30, center_x=540):
    if not text:
        return
    font = _font(HEADER_FONT, size * scale)
    w = font.getlength(text)
    x = center_x * scale - w / 2.0
    draw.text((x, y * scale), text, font=font, fill=theme["muted"])
    uy = (y + size * 1.45) * scale
    draw.line([(x - 6 * scale, uy), (x + w + 6 * scale, uy)], fill=(200, 196, 188),
              width=max(1, int(2 * scale)))
