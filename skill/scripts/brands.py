# -*- coding: utf-8 -*-
"""
Bộ thương hiệu (logo + thông tin sản phẩm) cho video quảng cáo
==============================================================
Mỗi thương hiệu là một thư mục trong skill/assets/brand/<id>/ gồm các PNG nền trong suốt
và brand.json:
  {id, name, aliases, domain, about, facts: [...], colors, logos: {kiểu: {file, aspect, description}},
   watermark: <kiểu logo đóng dấu góc màn hình>}

Phần tử {"type": "logo", "brand": "my-brand", "variant": "wordmark", "x", "y", "w" | "h"} và
{"type": "screen", "brand": "my-brand", "name": "home", "x", "y", "h" | "w"} (ảnh chụp màn hình app
trong khung điện thoại, brand.json "screens") được đổi thành phần tử ảnh (vẽ nét rồi tô màu, xem
raster_draw.py) ngay lúc dựng, nên project chỉ lưu tên thương hiệu và tên ảnh, không lưu đường dẫn
tuyệt đối.
"""
import functools
import json
import os
import re
import unicodedata

BRAND_DIR = os.environ.get("VIDEO_BRAND_DIR", os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "brand"))
LOGO_DUR = 1.6            # giây vẽ một logo: đủ thấy nét bút, không chiếm cả cảnh
SCREEN_DUR = 2.2          # giây vẽ một màn hình app: khung máy + giao diện, rồi tô màu
DEFAULT_VARIANT = "wordmark"


@functools.lru_cache(maxsize=None)
def load(brand_id):
    path = os.path.join(BRAND_DIR, brand_id, "brand.json")
    if not os.path.isfile(path):
        raise ValueError("Không có bộ thương hiệu \"%s\" (thiếu %s)" % (brand_id, path))
    with open(path, encoding="utf-8") as f:
        b = json.load(f)
    b["dir"] = os.path.dirname(path)
    return b


def list_brands():
    if not os.path.isdir(BRAND_DIR):
        return []
    return [load(d) for d in sorted(os.listdir(BRAND_DIR))
            if os.path.isfile(os.path.join(BRAND_DIR, d, "brand.json"))]


def _norm(s):
    """Chữ thường, bỏ dấu, chỉ giữ chữ / số và dấu chấm nằm giữa hai chữ (tên miền "example.vn"): dấu chấm cuối câu
    ("…biết tới Example.") không được dính vào tên."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"\.(?![a-z0-9])|(?<![a-z0-9])\.", " ", s)
    return re.sub(r"[^a-z0-9.]+", " ", s).strip()


def detect(text):
    """id thương hiệu được nhắc tới trong đoạn ý tưởng (so khớp tên/bí danh, bỏ dấu), hoặc None."""
    t = " %s " % _norm(text or "")
    for b in list_brands():
        for name in [b["name"]] + b.get("aliases", []):
            if " %s " % _norm(name) in t:
                return b["id"]
    return None


def logo_path(brand_id, variant=None):
    b = load(brand_id)
    v = variant or DEFAULT_VARIANT
    if v not in b["logos"]:
        raise ValueError("Thương hiệu %s không có kiểu logo \"%s\" (có: %s)"
                         % (b["name"], v, ", ".join(b["logos"])))
    return os.path.join(b["dir"], b["logos"][v]["file"]), b["logos"][v]["aspect"]


def watermark_path(brand_id, dark=False):
    """PNG logo đóng dấu góc màn hình (kiểu "watermark" trong brand.json, mặc định biểu tượng + chữ để người xem
    nhận ra thương hiệu); nền tối thì lấy bản trắng cùng kiểu nếu có."""
    b = load(brand_id)
    v = b.get("watermark") or DEFAULT_VARIANT
    if dark and v + "-white" in b["logos"]:
        v += "-white"
    return logo_path(brand_id, v)[0]


def screen_path(brand_id, name):
    b = load(brand_id)
    screens = b.get("screens") or {}
    if name not in screens:
        raise ValueError("Thương hiệu %s không có ảnh màn hình \"%s\" (có: %s)"
                         % (b["name"], name, ", ".join(screens) or "chưa có"))
    return os.path.join(b["dir"], screens[name]["file"]), screens[name]["aspect"]


def screen_to_image(spec):
    """Phần tử screen -> phần tử ảnh (mặc định cao 1000 px, rộng theo tỉ lệ máy)."""
    path, aspect = screen_path(spec.get("brand"), spec.get("name"))
    out = {k: v for k, v in spec.items() if k not in ("type", "brand", "name")}
    if "w" in spec:
        out["h"] = round(float(spec["w"]) / aspect, 1)
    else:
        out["h"] = float(spec.get("h", 1000))
        out["w"] = round(out["h"] * aspect, 1)
    out.update(type="image", path=path)
    out.setdefault("dur", SCREEN_DUR)
    return out


def logo_to_image(spec):
    """Phần tử logo -> phần tử ảnh của raster_draw (đúng tỉ lệ logo, vẽ nhanh)."""
    path, aspect = logo_path(spec.get("brand"), spec.get("variant"))
    out = {k: v for k, v in spec.items() if k not in ("type", "brand", "variant")}
    if "w" in spec:
        out["h"] = round(float(spec["w"]) / aspect, 1)
    elif "h" in spec:
        out["w"] = round(float(spec["h"]) * aspect, 1)
    else:
        out["w"] = 600.0
        out["h"] = round(600.0 / aspect, 1)
    out.update(type="image", path=path)
    out.setdefault("dur", LOGO_DUR)
    out.setdefault("ink", "skeleton" if aspect < 1.4 else "grid")   # biểu tượng nét mảnh: lần theo xương nét
    return out


def prompt_block(brand_id):
    """Đoạn mô tả thương hiệu đưa vào yêu cầu viết kịch bản."""
    b = load(brand_id)
    lines = ["Thương hiệu: %s (brand id \"%s\", website %s)." % (b["name"], b["id"], b.get("domain", "")),
             "Sản phẩm: %s" % b.get("about", "")]
    if b.get("facts"):
        lines.append("Thông tin được phép nói: " + "; ".join(b["facts"]))
    if b.get("slogan"):
        lines.append("Khẩu hiệu (dùng nguyên văn khi cần, hợp với lời kêu gọi cuối): " + ", ".join(b["slogan"]))
    lines.append("Logo có sẵn (variant: mô tả, tỉ lệ rộng/cao):")
    for k, v in b["logos"].items():
        lines.append("  - %s: %s, tỉ lệ %.2f" % (k, v["description"], v["aspect"]))
    if b.get("screens"):
        lines.append("Ảnh chụp màn hình app thật trong khung điện thoại (phần tử screen, name: nội dung, tỉ lệ %.2f):"
                     % next(iter(b["screens"].values()))["aspect"])
        for k, v in b["screens"].items():
            lines.append("  - %s: %s" % (k, v["description"]))
    return "\n".join(lines)
