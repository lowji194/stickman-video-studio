# -*- coding: utf-8 -*-
"""
Khung video và vị trí các lớp
=============================
Kịch bản luôn đặt hình trong toạ độ khung gốc 1080×1920 (vùng vẽ x 40–1040, y 130–1395): prompt, kiểm tra
bố cục và dự án cũ không phụ thuộc khung xuất. Khi dựng, engine vẽ lớp hình thu nhỏ k lần rồi đặt ở
(ox, oy) trong khung xuất; header, logo góc và phụ đề có vị trí riêng của từng khung.

  * "9x16"      1080×1920 (mặc định — kích thước chuẩn để đăng TikTok / Reels / Shorts), chừa chỗ cho giao diện:
                thanh trên (~0–190), cột nút bên phải (x > ~940, y ~700–1600), tên kênh + mô tả (y > ~1500),
                mép bị cắt trên máy màn dài
  * "4x5"       1080×1350: cho bảng tin Facebook / Instagram (TikTok vẫn nhận nhưng thêm dải nền trên dưới)
  * "9x16_full" 1080×1920 dùng hết khung (bố cục cũ)

Logo góc (wm_y, wm_right; cao WATERMARK_H) ở khung 1080×1920 phải nằm trong dải 4:5 giữa khung (y 285–1635):
bảng tin Facebook / Instagram cắt video 9:16 còn đúng dải đó, logo ở y < 285 bị cắt ngang. Logo vẽ ngay trên nền,
dưới mọi nội dung (hình, chữ, phụ đề đè lên logo).
  * "cover"     ảnh bìa 1080×1920: hình của cảnh mở đầu ở nửa dưới, nửa trên dành cho tên video
"""

WATERMARK_H = 60               # logo biểu tượng + chữ tên thương hiệu (thường rộng ~3–4 lần cao)
WM_TALL_Y = 304                # mép trên logo ở khung 1080×1920: dưới mép dải 4:5 (285) một chút

FULL = {
    "size": (1080, 1920),
    "k": 1.0, "ox": 0.0, "oy": 0.0,          # lớp hình: toạ độ khung gốc * k + (ox, oy)
    "header_y": 78, "wm_y": WM_TALL_Y, "wm_right": 48,
    "cap_y": 1470, "cap_w": 960,             # đường chân chữ phụ đề, bề rộng tối đa (căn giữa x 540)
    "card_l": 80, "card_r": 80,              # khối chữ mở đầu / lời kết (khâu hoàn thiện)
}

_K = 0.83
FRAMES = {
    "4x5": {
        "size": (1080, 1350),
        # vùng vẽ gốc 1000×1265 -> 830×1050 ở x 110–940 (lệch trái một chút: cột nút TikTok bên phải),
        # y 100–1150; header trên cùng, phụ đề ở dải 1180–1260
        "k": _K, "ox": 110 - 40 * _K, "oy": 100 - 130 * _K,
        "header_y": 34, "wm_y": 22, "wm_right": 44,
        "cap_y": 1236, "cap_w": 900,
        "card_l": 80, "card_r": 80,
    },
    "9x16": {
        "size": (1080, 1920),
        # vùng vẽ gốc -> x 95–925, y 280–1330
        "k": _K, "ox": 95 - 40 * _K, "oy": 280 - 130 * _K,
        "header_y": 206, "wm_y": WM_TALL_Y, "wm_right": 48,
        "cap_y": 1418, "cap_w": 780,         # x 150–930: không chạm cột nút bên phải
        "card_l": 110, "card_r": 170,
    },
    "9x16_full": FULL,
    "16x9": {
        "size": (1920, 1080), "k": .62, "ox": 625, "oy": 14,
        "header_y": 35, "wm_y": 40, "wm_right": 48,
        "cap_y": 985, "cap_w": 1620, "card_l": 120, "card_r": 120,
    },
    "cover": {
        "size": (1080, 1920),
        # vùng vẽ gốc -> x 200–880, y ~800–1660 (lưới trang cá nhân TikTok cắt ảnh bìa còn 3:4 ở giữa)
        "k": 0.68, "ox": 200 - 40 * 0.68, "oy": 800 - 130 * 0.68,
        "header_y": 250, "wm_y": WM_TALL_Y, "wm_right": 48,
        "cap_y": 0, "cap_w": 0,
        "card_l": 110, "card_r": 110,
    },
}
DEFAULT = "9x16"
LABELS = {"16x9": "1920 × 1080 · 16:9", "4x5": "1080 × 1350 · 4:5", "9x16": "1080 × 1920 · 9:16", "9x16_full": "1080 × 1920 · 9:16"}


def frame_id(settings):
    """Khung của dự án theo cài đặt; dự án lưu safe_area (bản trước) được hiểu là 9:16."""
    f = settings.get("frame")
    if f in FRAMES and f != "cover":
        return f
    return DEFAULT


def layout(spec):
    """Bố cục của một cảnh theo spec["frame"] (thiếu thì theo safe_area cũ, rồi mặc định)."""
    if isinstance(spec.get("layout"), dict):        # bố cục tính riêng (ảnh bìa co giãn theo hình)
        return spec["layout"]
    f = spec.get("frame")
    if f in FRAMES:
        return FRAMES[f]
    if "safe_area" in spec:
        return FRAMES["9x16"] if spec["safe_area"] else FULL
    return FRAMES[DEFAULT]
