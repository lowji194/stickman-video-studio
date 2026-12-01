# -*- coding: utf-8 -*-
"""
Video quảng cáo có thương hiệu
==============================
Bộ thương hiệu nằm ở skill/assets/brand/<id>/ (logo PNG, ảnh màn hình app trong khung điện thoại, brand.json với
những điều được phép nói), đọc qua skill/scripts/brands.py. Ở đây:

  brand_of(pid)        thương hiệu của dự án; chưa chọn thì tự nhận từ ý tưởng (một lần) và bật logo góc màn hình
  ad_block(brand)      đoạn đưa vào yêu cầu viết lời / thiết kế hình: khung kể quảng cáo (prompts/ads.md) + thông tin
                       thương hiệu; "" khi không phải video quảng cáo
  asset_brand(pid, ...)   thương hiệu lấy logo / ảnh màn hình cho phần hình, kể cả video không quảng cáo mà người
                       dùng nhờ chèn logo (assets_block: thông tin thương hiệu không kèm khung quảng cáo)
  name_errors(texts, brand)   lời chưa nhắc tên thương hiệu lần nào
  watermark_path(p)    PNG logo đóng dấu góc màn hình (None khi tắt)

Phần hình do loại video tự lo: vẽ tay có phần tử logo / screen (skill/scripts/brands.py).
"""
import os
import re
import sys
import unicodedata

from . import store

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SKILL_SCRIPTS = os.environ.get("VIDEO_SKILL_SCRIPTS", os.path.join(REPO, "skill", "scripts"))
if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)
import brands  # noqa: E402


def brand_of(pid):
    """Thương hiệu của dự án. Dự án chưa chọn thì tự nhận từ ý tưởng (một lần) rồi lưu lại;
    "" nghĩa là người dùng đã chọn "không có thương hiệu"."""
    p = store.load(pid)
    if "brand" not in p["settings"]:
        found = brands.detect(p.get("prompt", "")) or ""
        store.update(pid, lambda q: q["settings"].update(brand=found, watermark=bool(found)))
        return found or None
    return p["settings"]["brand"] or None


def asset_brand(pid, *texts):
    """Bộ thương hiệu lấy được logo / ảnh màn hình cho phần hình. Video quảng cáo: thương hiệu của dự án. Không phải
    quảng cáo nhưng yêu cầu sửa hình / lời đọc nhắc tên thương hiệu ("chèn logo <tên thương hiệu>"): thương hiệu đó, lưu vào
    settings.asset_brand để lần sửa sau ("đổi sang icon") và lúc dựng vẫn tìm được ảnh. None khi không có."""
    found = brand_of(pid) or brands.detect(" ".join(t or "" for t in texts))
    p = store.load(pid)
    if found and found != p["settings"]["brand"] and found != p["settings"].get("asset_brand"):
        store.update(pid, lambda q: q["settings"].__setitem__("asset_brand", found))
    return found or p["settings"].get("asset_brand") or None


def render_brand(p):
    """Thương hiệu để dựng thẻ logo / màn hình: của dự án, hoặc thương hiệu người dùng đã nhờ chèn (asset_brand)."""
    st = p.get("settings") or {}
    return st.get("brand") or st.get("asset_brand") or None


def assets_block(brand, ad_brand=None):
    """Video không quảng cáo mà vẫn cần logo / ảnh màn hình thật: thông tin bộ thương hiệu, không kèm khung kể quảng
    cáo. "" khi là video quảng cáo (ad_block đã có) hoặc không có thương hiệu."""
    if not brand or brand == ad_brand:
        return ""
    return ("\n\nKhông phải video quảng cáo, nhưng lời hoặc yêu cầu có nhắc tới thương hiệu dưới đây. Khi cần cho "
            "thấy sản phẩm (người dùng yêu cầu, hoặc câu nhắc tên sản phẩm / một bước trong app), dùng logo và ảnh "
            "màn hình thật của bộ thương hiệu thay cho đạo cụ chung hay điện thoại tự vẽ. Không thêm logo hay lời "
            "kêu gọi vào những câu không cần.\n\n" + brands.prompt_block(brand))


def ad_block(brand):
    """Khung kể chuyện quảng cáo + thông tin thương hiệu, nối vào cuối yêu cầu gửi Claude."""
    if not brand:
        return ""
    with open(os.path.join(HERE, "prompts", "ads.md"), encoding="utf-8") as f:
        rules = f.read().strip()
    return "\n\nĐây là video quảng cáo.\n\n%s\n\n%s" % (rules, brands.prompt_block(brand))


def check_id(brand_id):
    """Kiểm tra id thương hiệu người dùng chọn (None / "" = bỏ qua); sai -> HTTPException 400."""
    if not brand_id:
        return
    try:
        brands.load(brand_id)
    except ValueError as exc:
        from fastapi import HTTPException
        raise HTTPException(400, str(exc))


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def name_errors(texts, brand):
    if not brand:
        return []
    b = brands.load(brand)
    names = [_norm(n) for n in [b["name"]] + b.get("aliases", [])]
    joined = _norm(" ".join(texts))
    if any(n and n in joined for n in names):
        return []
    return ["Video quảng cáo %s nhưng lời đọc chưa nhắc tên %s lần nào (giới thiệu sản phẩm và lời kêu gọi ở câu "
            "cuối phải nói tên)." % (b["name"], b["name"])]


def watermark_path(p, dark=False):
    """Logo đóng dấu góc màn hình (None khi tắt). Mọi engine vẽ nó NGAY TRÊN NỀN, dưới mọi nội dung: hình, chữ,
    phụ đề đè lên logo chứ không bao giờ ngược lại."""
    st = p.get("settings") or {}
    if not (st.get("brand") and st.get("watermark")):
        return None
    try:
        return brands.watermark_path(st["brand"], dark)
    except ValueError:
        return None

