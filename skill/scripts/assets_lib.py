# -*- coding: utf-8 -*-
"""
Thư viện hình vẽ tay (bản Việt)
==============================
Hai nguồn hình, cùng một kiểu nét rung tay + vẽ từng nét:

1. Vật vẽ bằng code (BUILDERS): house, bubble, chart, stairs, doc, plane,
   motorbike, heart, money, calendar, pin, spiral.
   Toạ độ (x, y) là góc trên-trái khung bao, kích thước w/h (có mặc định).

2. Icon nét mảnh Tabler (type "icon", "name": tên icon trên tabler.io/icons).
   Lần đầu dùng sẽ tải SVG về assets/icons/tabler/ (bản quyền MIT, ghim
   phiên bản TABLER_VERSION), sau đó chạy offline. Đường SVG được đổi thành
   các nét, thêm rung tay, vẽ lần lượt như người vẽ.

3. Hình SVG vẽ tay (type "svg", "name": tên file trong assets/svg/). Nét vẽ tay viết
   sẵn bằng SVG, giữ màu nhấn trong bảng SVG_PALETTE, tô nền pastel theo data-fill.

Mỗi builder: (spec, x, y, rng, theme, width, amp, fc, font) -> (strokes, texts)
"""
import math
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

from sketch import (MIN_TEXT, CHAR_SPEED, DRAW_SPEED, Stroke, TextRun, _arc_points, _chain, _dot,
                    _seg_points, arrow_head, ellipse_path, fit_size, hand_line, hand_polyline, head_size,
                    near_circle, round_rect_path)  # noqa: F401  (fit_size: dùng lại từ module khác)

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
ICON_DIR = os.path.join(_ASSETS, "icons", "tabler")
TABLER_VERSION = "3.46.0"
TABLER_URL = "https://cdn.jsdelivr.net/npm/@tabler/icons@%s/icons/outline/%s.svg"


# ----------------------------------------------------------------- tiện ích
def _col(spec, key, default):
    return tuple(spec[key]) if spec.get(key) else default


def _fill(spec, default=None):
    """Màu tô của spec: [r,g,b] -> tuple; true -> default; false -> None."""
    f = spec.get("fill", default)
    if f is False or f is None:
        return None
    if isinstance(f, (list, tuple)):
        return tuple(f)
    return default


def _label(spec, cx, top, delay, fc, font, size=36, key="text", color_key="text_color"):
    """Nhãn chữ căn giữa tại (cx, top), hiện sau khi hình vẽ xong."""
    if not spec.get(key):
        return []
    return [TextRun(spec[key], cx, top, size=int(spec.get("text_size", size)),
                    color=_col(spec, color_key, fc), align="center",
                    per_char=spec.get("per_char", True), delay=delay, font=font)]


def _poly(pts, rng, amp, step=12.0):
    """Nối các đỉnh bằng đoạn thẳng rung tay (đỉnh giữ nguyên)."""
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        out += hand_line(a, b, rng, amp=amp, step=step)[1:]
    return out


def _resample(pts, step=8.0):
    """Chia nhỏ đường gấp khúc để độ rung tay phân bố đều."""
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        out += _seg_points(a, b, step)[1:]
    return out


def _closed(pts, rng, amp):
    jit = hand_polyline(pts, rng, amp=amp)
    jit[-1] = jit[0]
    return jit


def _lerp(c, bg, a):
    return tuple(int(round(b + (x - b) * a)) for x, b in zip(c, bg))


GREEN_FILL = (212, 238, 206)
PAPER = (255, 255, 255)


# ----------------------------------------------------------------- vật vẽ bằng code
# house / motorbike / plane / stairs / heart / pin giờ dựng bằng hình SVG (sketch.SVG_ROUTES); các builder
# dưới đây chỉ còn dùng khi gọi trực tiếp.
def build_house(spec, x, y, rng, theme, width, amp, fc, font):
    w, h = float(spec.get("w", 260)), float(spec.get("h", 240))
    eave = y + h * 0.42
    walls = _poly([(x + w * 0.08, eave), (x + w * 0.08, y + h), (x + w * 0.92, y + h),
                   (x + w * 0.92, eave), (x + w * 0.08, eave)], rng, amp)
    roof = _poly([(x - w * 0.02, eave + 4), (x + w / 2, y), (x + w * 1.02, eave + 4)], rng, amp)
    dw, dh = w * 0.18, h * 0.3
    door = _poly([(x + w / 2 - dw / 2, y + h), (x + w / 2 - dw / 2, y + h - dh),
                  (x + w / 2 + dw / 2, y + h - dh), (x + w / 2 + dw / 2, y + h)], rng, amp * 0.6)
    strokes = [Stroke(walls, width=width, color=fc), Stroke(roof, width=width, color=fc),
               Stroke(door, width=width * 0.9, color=fc)]
    ws = w * 0.15
    for wx in (x + w * 0.2, x + w * 0.8 - ws):
        strokes.append(Stroke(hand_polyline(round_rect_path(wx, eave + h * 0.12, ws, ws * 0.8, 2, 8),
                                            rng, amp=0.5), width=width * 0.85, color=fc))
    end = _chain(strokes)
    return strokes, _label(spec, x + w / 2, y + h + 14, end, fc, font)


def _speech_path(x, y, w, h, tail, step=16.0):
    """Viền bong bóng thoại MỘT nét khép kín, đuôi nằm trong viền (không có vạch cắt ngang chân đuôi,
    nền tô phủ cả đuôi). Đi theo chiều kim đồng hồ từ góc trên-trái."""
    r = max(0.0, min(h / 2.0 - 1, w / 2.0 - 1, 44.0))
    d = -1 if tail == "left" else 1
    tx = x + w * (0.27 if tail == "left" else 0.73)
    base = max(28.0, min(70.0, w * 0.16))
    tip = (tx + d * w * 0.09, y + h + max(36.0, h * 0.45))
    pts = []
    pts += _arc_points(x + r, y + r, r, 180, 270)
    pts += _seg_points((x + r, y), (x + w - r, y), step)[1:]
    pts += _arc_points(x + w - r, y + r, r, 270, 360)[1:]
    pts += _seg_points((x + w, y + r), (x + w, y + h - r), step)[1:]
    pts += _arc_points(x + w - r, y + h - r, r, 0, 90)[1:]
    # cạnh dưới đi từ phải sang trái, chèn đuôi
    a, b = tx + base / 2.0, tx - base / 2.0
    pts += _seg_points((x + w - r, y + h), (a, y + h), step)[1:]
    pts += _seg_points((a, y + h), tip, step)[1:]
    pts += _seg_points(tip, (b, y + h), step)[1:]
    pts += _seg_points((b, y + h), (x + r, y + h), step)[1:]
    pts += _arc_points(x + r, y + h - r, r, 90, 180)[1:]
    pts += _seg_points((x, y + h - r), (x, y + r), step)[1:]
    pts.append(pts[0])
    return pts


def build_bubble(spec, x, y, rng, theme, width, amp, fc, font):
    """Bong bóng thoại ("speech", một nét có đuôi) hoặc suy nghĩ ("thought"), chữ bên trong tự vừa khung."""
    w, h = float(spec.get("w", 320)), float(spec.get("h", 120))
    tail = spec.get("tail", "left")
    tx = x + w * (0.25 if tail == "left" else 0.75)
    strokes = []
    if spec.get("style", "speech") == "thought":
        # đám mây: một vòng cung lượn sóng quanh hình elip + 2 vòng tròn nhỏ dẫn xuống
        cx, cy, rx, ry = x + w / 2, y + h / 2, w / 2, h / 2
        pts, bumps = [], max(8, int((w + h) / 45))
        for i in range(bumps * 10 + 1):
            a = 2 * math.pi * i / (bumps * 10)
            k = 1 + 0.09 * abs(math.sin(a * bumps / 2))
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        strokes.append(Stroke(_closed(pts, rng, amp * 0.4), width=width, color=fc))
        d = 1 if tail == "right" else -1
        for i, rr in enumerate((h * 0.09, h * 0.055)):
            strokes.append(Stroke(near_circle(tx + d * i * h * 0.15, y + h + h * 0.16 + i * h * 0.17,
                                              rr, rng, amp=0.3, sweep=362, n=12),
                                  width=width * 0.85, color=fc, fill=_fill(spec)))
    else:
        strokes.append(Stroke(_closed(_speech_path(x, y, w, h, tail), rng, amp * 0.8), width=width, color=fc))
    end = _chain(strokes)
    ts = int(spec.get("text_size") or fit_size(spec.get("text", ""), w * 0.8, h * 0.5, lo=28, hi=90))
    texts = _label(spec, x + w / 2, y + h / 2 - ts * 0.62, end, fc, font, size=ts)
    return strokes, texts


def build_chart(spec, x, y, rng, theme, width, amp, fc, font):
    """Biểu đồ đường (mặc định đi lên): trục có vạch, đường số liệu có chấm ở mỗi điểm, mũi tên ở cuối,
    tuỳ chọn "area": true tô nhạt vùng dưới đường."""
    w, h = float(spec.get("w", 360)), float(spec.get("h", 220))
    vals = spec.get("values") or [0.1, 0.32, 0.24, 0.52, 0.45, 0.74, 0.66, 0.95]
    lo, hi = min(vals), max(vals)
    pad = h * 0.06
    pts = [(x + w * 0.04 + (w * 0.92) * i / (len(vals) - 1),
            y + h - pad - (v - lo) / ((hi - lo) or 1) * (h - 2 * pad))
           for i, v in enumerate(vals)]
    color = _col(spec, "color", theme.get("green", fc))
    strokes = []
    if spec.get("axes", True):
        strokes.append(Stroke(_poly([(x - 10, y - 14), (x - 10, y + h + 10), (x + w + 14, y + h + 10)],
                                    rng, amp * 0.6), width=width * 0.85, color=fc, dur=0.4))
        for i in range(1, 4):
            tx = x - 10 + (w + 24) * i / 4.0
            strokes.append(Stroke([(tx, y + h + 10), (tx, y + h + 20)], width=width * 0.7, color=fc, dur=0.04))
    if spec.get("area"):
        area = [(pts[0][0], y + h + 8)] + pts + [(pts[-1][0], y + h + 8), (pts[0][0], y + h + 8)]
        strokes.append(Stroke(area, width=0, fill=_lerp(color, theme["bg"], 0.25), dur=0.05))
    line = Stroke(_poly(pts, rng, amp * 0.5, step=10), width=width * 1.15, color=color)
    strokes.append(line)
    t = _chain(strokes)
    dots = [_dot(p, width * 2.6, color) for p in pts[:-1]]
    for d_ in dots:
        d_.dur = 0.03
    t = _chain(dots, start=t, gap=0.01)
    if spec.get("arrow", True):
        (ax, ay), (bx, by) = pts[-2], pts[-1]
        strokes.append(arrow_head((bx, by), math.atan2(by - ay, bx - ax), head_size(math.hypot(w, h) * 0.6),
                                  width * 1.05, color, rng, delay=t))
        t += 0.16
    strokes += dots
    return strokes, _label(spec, x + w / 2, y + h + 30, t, color, font)


def build_stairs(spec, x, y, rng, theme, width, amp, fc, font):
    """Cầu thang đi lên từ trái sang phải (tiến bộ / trưởng thành)."""
    w, h = float(spec.get("w", 320)), float(spec.get("h", 260))
    n = int(spec.get("steps", 5))
    sw, sh = w / n, h / n
    pts = [(x, y + h)]
    for i in range(n):
        pts += [(x + i * sw, y + h - (i + 1) * sh), (x + (i + 1) * sw, y + h - (i + 1) * sh)]
    color = _col(spec, "color", theme.get("green", fc))
    strokes = [Stroke(_poly(pts, rng, amp * 0.5, step=10), width=width * 1.1, color=color)]
    if spec.get("arrow", True):
        tip = (x + w + sw * 0.4, y - sh * 0.6)
        strokes.append(Stroke(_poly([pts[-1], tip], rng, 0.3), width=width * 1.1, color=color))
    end = _chain(strokes)
    if spec.get("arrow", True):
        strokes.append(arrow_head(tip, math.atan2(tip[1] - pts[-1][1], tip[0] - pts[-1][0]), 28, width, color,
                                  rng, delay=end))
    return strokes, _label(spec, x + w / 2, y + h + 18, end, color, font)


def build_doc(spec, x, y, rng, theme, width, amp, fc, font):
    """Tờ giấy / văn bản: tờ giấy trắng có góc gấp, tiêu đề đỏ (tuỳ chọn) to theo tờ, các dòng "chữ" là
    những gạch rung tay gồm 2–3 "từ" dài ngắn khác nhau; số dòng theo chiều cao tờ."""
    w, h = float(spec.get("w", 380)), float(spec.get("h", 260))
    f = min(w, h) * 0.13
    outline = [(x, y), (x + w - f, y), (x + w, y + f), (x + w, y + h), (x, y + h), (x, y)]
    strokes = [Stroke(_closed(_resample(outline, 10.0), rng, amp * 0.8), width=width, color=fc,
                      fill=_fill(spec, PAPER) or PAPER, dur=max(0.5, 2 * (w + h) / (DRAW_SPEED * 1.6)))]
    fold = [(x + w - f, y), (x + w - f, y + f), (x + w, y + f), (x + w - f, y)]
    strokes.append(Stroke(_closed(_resample(fold, 6.0), rng, 0.3), width=width * 0.8, color=fc,
                          fill=(248, 216, 190), dur=0.12))
    t = _chain(strokes)
    texts = []
    top = y + h * 0.07
    if spec.get("text"):
        ts = int(spec.get("text_size") or fit_size(spec["text"], (w - 2 * f) * 0.9, h * 0.14, lo=30, hi=90))
        texts.append(TextRun(spec["text"], x + w / 2, top, size=ts,
                             color=_col(spec, "text_color", theme["warn"]), align="center",
                             delay=t, font=font))
        t += max(len(spec["text"]) * CHAR_SPEED * 0.5, MIN_TEXT)
        top += ts * 1.45
    else:
        top += f
    lines = spec.get("lines")
    avail = y + h - h * 0.08 - top
    rows = len(lines) if isinstance(lines, list) else int(lines or 0) or max(3, min(8, int(avail / 60)))
    gap = avail / max(rows, 1)
    lc = theme.get("line", fc)
    strokes_l = []
    for i in range(rows):
        ly = top + gap * (i + 0.5)
        x0, x1 = x + w * 0.1, x + w * (0.62 if i == rows - 1 else 0.9)
        # chia dòng thành 2–3 "từ"
        k = 2 + (i % 2)
        cuts = sorted(rng.uniform(0.25, 0.75) for _ in range(k - 1))
        bounds = [0.0] + cuts + [1.0]
        for a, b in zip(bounds, bounds[1:]):
            sx, ex = x0 + (x1 - x0) * a, x0 + (x1 - x0) * b - (w * 0.035 if b < 1.0 else 0)
            if ex - sx > 8:   # gạch "chữ" vẽ nhanh như viết lướt
                strokes_l.append(Stroke(hand_line((sx, ly), (ex, ly), rng, amp=0.7, step=12),
                                        width=width * 0.75, color=lc, dur=max(0.06, (ex - sx) / (DRAW_SPEED * 1.8))))
    _chain(strokes_l, start=t, gap=0.01)
    return strokes + strokes_l, texts


def build_plane(spec, x, y, rng, theme, width, amp, fc, font):
    """Máy bay nhìn ngang, mũi hướng sang phải."""
    w, h = float(spec.get("w", 240)), float(spec.get("h", 100))
    cy = y + h * 0.55
    body = ellipse_path(x + w * 0.5, cy, w * 0.48, h * 0.16, 0, 360, n=30, rng=rng, amp=amp * 0.4)
    wing = _poly([(x + w * 0.58, cy), (x + w * 0.38, y + h), (x + w * 0.3, y + h), (x + w * 0.42, cy)],
                 rng, amp * 0.4)
    fin = _poly([(x + w * 0.1, cy - h * 0.1), (x + w * 0.02, y), (x + w * 0.12, y),
                 (x + w * 0.24, cy - h * 0.14)], rng, amp * 0.4)
    strokes = [Stroke(body, width=width, color=fc), Stroke(wing, width=width, color=fc),
               Stroke(fin, width=width, color=fc)]
    end = _chain(strokes)
    return strokes, _label(spec, x + w / 2, y + h + 12, end, fc, font)


def build_motorbike(spec, x, y, rng, theme, width, amp, fc, font):
    """Xe máy kiểu xe số: 2 bánh, khung, yên, ghi-đông."""
    w, h = float(spec.get("w", 280)), float(spec.get("h", 160))
    r = h * 0.25
    bl, br = (x + r, y + h - r), (x + w - r, y + h - r)
    strokes = [Stroke(near_circle(bl[0], bl[1], r, rng, amp=0.5, sweep=362, n=22), width=width, color=fc),
               Stroke(near_circle(br[0], br[1], r, rng, amp=0.5, sweep=362, n=22), width=width, color=fc)]
    body = _poly([(bl[0] - r * 1.05, bl[1] - r * 0.15), (bl[0] - r * 0.6, bl[1] - r * 1.05),
                  (x + w * 0.1, y + h * 0.36), (x + w * 0.45, y + h * 0.36),
                  (x + w * 0.5, y + h * 0.66), (x + w * 0.62, y + h * 0.66),
                  (x + w * 0.73, y + h * 0.26)], rng, amp * 0.5)
    strokes.append(Stroke(body, width=width, color=fc))
    strokes.append(Stroke(_poly([(x + w * 0.72, y + h * 0.16), br], rng, 0.4), width=width, color=fc))
    end = _chain(strokes)
    return strokes, _label(spec, x + w / 2, y + h + 12, end, fc, font)


def build_heart(spec, x, y, rng, theme, width, amp, fc, font):
    """Trái tim viền mực, tô hồng; "broken": true thêm vết nứt zig-zag."""
    w = float(spec.get("w", 140))
    s = w / 34.0
    cx, cy = x + w / 2, y + w * 0.36
    pts = []
    for i in range(61):
        t = 2 * math.pi * i / 60
        hx = 16 * math.sin(t) ** 3
        hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + hx * s, cy - hy * s))
    strokes = [Stroke(_closed(pts, rng, amp * 0.5), width=width, color=fc, fill=_fill(spec, (245, 196, 196)))]
    if spec.get("broken"):
        crack = [(cx, cy - 5 * s), (cx - 3 * s, cy + 1 * s), (cx + 2 * s, cy + 6 * s),
                 (cx - 2 * s, cy + 11 * s), (cx, cy + 17 * s)]
        strokes.append(Stroke(crack, width=width, color=fc))
    end = _chain(strokes)
    return strokes, _label(spec, cx, y + w + 6, end, _col(spec, "color", theme["warn"]), font)


def build_money(spec, x, y, rng, theme, width, amp, fc, font):
    """Tờ tiền: viền mực, nền xanh lá, khung trong xanh đậm; chữ (vd. "3,5 triệu") ở giữa, hoặc huy hiệu tròn."""
    w, h = float(spec.get("w", 260)), float(spec.get("h", 130))
    green = _col(spec, "color", theme.get("green", fc))
    strokes = [Stroke(_closed(round_rect_path(x, y, w, h, 10), rng, amp), width=width, color=fc,
                      fill=_fill(spec, GREEN_FILL) or GREEN_FILL),
               Stroke(_closed(round_rect_path(x + 13, y + 13, w - 26, h - 26, 7), rng, amp * 0.5),
                      width=width * 0.7, color=green)]
    if not spec.get("text"):
        strokes.append(Stroke(near_circle(x + w / 2, y + h / 2, h * 0.24, rng, amp=0.4, sweep=362),
                              width=width * 0.85, color=green, fill=(250, 238, 180)))
    end = _chain(strokes)
    ts = int(spec.get("text_size") or fit_size(spec.get("text", ""), (w - 26) * 0.84, h * 0.46, lo=36))
    return strokes, _label(spec, x + w / 2, y + h / 2 - ts * 0.62, end,
                           _col(spec, "text_color", tuple(int(c * 0.8) for c in green)), font, size=ts)


def build_calendar(spec, x, y, rng, theme, width, amp, fc, font):
    """Tờ lịch: thân (tô được), dải đầu tô hồng đỏ, 2 khoen; chữ lớn ở giữa thân hoặc lưới ô ngày."""
    w, h = float(spec.get("w", 220)), float(spec.get("h", 200))
    hb = y + h * 0.26
    rr = min(14.0, w * 0.07)
    body = Stroke(_closed(round_rect_path(x, y, w, h, rr), rng, amp), width=width, color=fc,
                  fill=_fill(spec, PAPER) or PAPER)
    head = [(x, hb)] + _seg_points((x, hb), (x, y + rr), 10)[1:] + _arc_points(x + rr, y + rr, rr, 180, 270)[1:] \
        + _seg_points((x + rr, y), (x + w - rr, y), 10)[1:] + _arc_points(x + w - rr, y + rr, rr, 270, 360)[1:] \
        + _seg_points((x + w, y + rr), (x + w, hb), 10)[1:] + [(x, hb)]
    header = Stroke(head, width=0, fill=_col(spec, "header_fill", (245, 196, 196)), dur=0.05)
    divider = Stroke(hand_line((x, hb), (x + w, hb), rng, amp=0.6), width=width * 0.9, color=fc)
    strokes = [body, header, divider]
    for rx in (x + w * 0.28, x + w * 0.72):
        strokes.append(Stroke(hand_line((rx, y - h * 0.07), (rx, y + h * 0.09), rng, amp=0.3, step=6),
                              width=width * 1.25, color=fc, dur=0.08))
    if not spec.get("text"):
        lc = theme["muted"]
        for c in range(1, 4):
            gx = x + w * c / 4.0
            strokes.append(Stroke(hand_line((gx, hb + h * 0.06), (gx, y + h - h * 0.06), rng, amp=0.4),
                                  width=width * 0.55, color=lc, dur=0.06))
        for r_ in range(1, 3):
            gy = hb + (y + h - hb) * r_ / 3.0
            strokes.append(Stroke(hand_line((x + w * 0.05, gy), (x + w * 0.95, gy), rng, amp=0.4),
                                  width=width * 0.55, color=lc, dur=0.06))
    end = _chain(strokes, gap=0.02)
    ts = int(spec.get("text_size") or fit_size(spec.get("text", ""), w * 0.8, (y + h - hb) * 0.6, lo=36))
    mid = (hb + y + h) / 2.0
    return strokes, _label(spec, x + w / 2, mid - ts * 0.62, end,
                           _col(spec, "text_color", theme["warn"]), font, size=ts)


def build_pin(spec, x, y, rng, theme, width, amp, fc, font):
    """Ghim bản đồ (giọt nước ngược) viền mực tô đỏ nhạt + nhãn địa danh bên dưới."""
    w = float(spec.get("w", 70))
    r = w / 2
    cx, cy = x + r, y + r
    pts = _arc_points(cx, cy, r, 150, 390, n=20) + [(cx, y + w * 1.45)]
    pts.append(pts[0])
    strokes = [Stroke(_closed(pts, rng, amp * 0.4), width=width, color=fc, fill=_fill(spec, (245, 196, 196))),
               Stroke(near_circle(cx, cy, r * 0.35, rng, amp=0.3, sweep=362), width=width * 0.9,
                      color=fc, fill=PAPER)]
    end = _chain(strokes)
    return strokes, _label(spec, cx, y + w * 1.5 + 8, end, fc, font, size=36)


def build_spiral(spec, x, y, rng, theme, width, amp, fc, font):
    """Vòng xoắn (rối, choáng, "vòng lặp")."""
    r = float(spec.get("r", 70))
    turns = float(spec.get("turns", 3.5))
    n = int(turns * 36)
    pts = [(x + r * (i / n) * math.cos(2 * math.pi * turns * i / n),
            y + r * (i / n) * math.sin(2 * math.pi * turns * i / n)) for i in range(n + 1)]
    strokes = [Stroke(pts, width=width, color=fc)]
    end = _chain(strokes)
    return strokes, _label(spec, x, y + r + 14, end, fc, font)


BUILDERS = {
    "house": build_house, "bubble": build_bubble, "chart": build_chart,
    "stairs": build_stairs, "doc": build_doc, "plane": build_plane,
    "motorbike": build_motorbike, "heart": build_heart, "money": build_money,
    "calendar": build_calendar, "pin": build_pin, "spiral": build_spiral,
}


# ----------------------------------------------------------------- icon Tabler
def fetch_icon(name):
    """Đường dẫn file SVG của icon; tải về một lần nếu chưa có."""
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError("Tên icon không hợp lệ: %r" % name)
    path = os.path.join(ICON_DIR, name + ".svg")
    if not os.path.exists(path):
        os.makedirs(ICON_DIR, exist_ok=True)
        url = TABLER_URL % (TABLER_VERSION, name)
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                data = r.read()
        except Exception as exc:
            raise RuntimeError("Không tải được icon '%s' (%s). Tra tên đúng ở tabler.io/icons"
                               % (name, exc))
        with open(path, "wb") as f:
            f.write(data)
    return path


_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _arc_to_points(p0, rx, ry, phi, large, sweep, p1, n=16):
    """Cung elip SVG (dạng điểm đầu-cuối) -> các điểm. Theo SVG spec F.6.5."""
    if rx == 0 or ry == 0:
        return [p1]
    cp, sp = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1, y1 = cp * dx + sp * dy, -sp * dx + cp * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        k = -k
    cx1, cy1 = k * rx * y1 / ry, -k * ry * x1 / rx
    cx = cp * cx1 - sp * cy1 + (p0[0] + p1[0]) / 2
    cy = sp * cx1 + cp * cy1 + (p0[1] + p1[1]) / 2
    a0 = math.atan2((y1 - cy1) / ry, (x1 - cx1) / rx)
    a1 = math.atan2((-y1 - cy1) / ry, (-x1 - cx1) / rx)
    da = a1 - a0
    if sweep and da < 0:
        da += 2 * math.pi
    elif not sweep and da > 0:
        da -= 2 * math.pi
    n = max(4, int(abs(da) / (2 * math.pi) * 32))
    out = []
    for i in range(1, n + 1):
        a = a0 + da * i / n
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        out.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
    return out


def _bezier(p0, c1, c2, p1, n=None):
    # chia theo độ dài (khoảng 5 đơn vị một điểm): cung lớn ở hình to không lộ góc gãy
    if n is None:
        n = max(8, min(64, int((math.dist(p0, c1) + math.dist(c1, c2) + math.dist(c2, p1)) / 5)))
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
                    u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1]))
    return out


def parse_path(d):
    """SVG path data -> danh sách nét (mỗi nét là list điểm)."""
    toks = _TOKEN.findall(d)
    paths, cur = [], []
    pos = start = (0.0, 0.0)
    last_ctrl = None
    cmd = None
    i = 0

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = pos if rel else (0.0, 0.0)
        if c == "Z":
            if cur:
                cur.append(start)
            pos = start
            last_ctrl = None
            if cur:
                paths.append(cur)
            cur = []
            continue
        if c == "M":
            if len(cur) > 1:
                paths.append(cur)
            pos = (ox + num(), oy + num())
            start = pos
            cur = [pos]
            cmd = "l" if rel else "L"        # cặp số tiếp theo sau M là lệnh L
            last_ctrl = None
            continue
        if not cur:
            cur = [pos]
        if c == "L":
            pos = (ox + num(), oy + num())
            cur.append(pos)
            last_ctrl = None
        elif c == "H":
            pos = ((pos[0] if rel else 0.0) + num(), pos[1])
            cur.append(pos)
            last_ctrl = None
        elif c == "V":
            pos = (pos[0], (pos[1] if rel else 0.0) + num())
            cur.append(pos)
            last_ctrl = None
        elif c in "CS":
            if c == "C":
                c1 = (ox + num(), oy + num())
            else:
                c1 = (2 * pos[0] - last_ctrl[0], 2 * pos[1] - last_ctrl[1]) if last_ctrl else pos
            c2 = (ox + num(), oy + num())
            p1 = (ox + num(), oy + num())
            cur += _bezier(pos, c1, c2, p1)
            pos, last_ctrl = p1, c2
        elif c in "QT":
            if c == "Q":
                q = (ox + num(), oy + num())
            else:
                q = (2 * pos[0] - last_ctrl[0], 2 * pos[1] - last_ctrl[1]) if last_ctrl else pos
            p1 = (ox + num(), oy + num())
            c1 = (pos[0] + 2 / 3 * (q[0] - pos[0]), pos[1] + 2 / 3 * (q[1] - pos[1]))
            c2 = (p1[0] + 2 / 3 * (q[0] - p1[0]), p1[1] + 2 / 3 * (q[1] - p1[1]))
            cur += _bezier(pos, c1, c2, p1)
            pos, last_ctrl = p1, q
        elif c == "A":
            rx, ry, phi = num(), num(), num()
            large, sweep = int(num()), int(num())
            p1 = (ox + num(), oy + num())
            cur += _arc_to_points(pos, rx, ry, phi, large, sweep, p1)
            pos = p1
            last_ctrl = None
        else:
            raise ValueError("Lệnh SVG chưa hỗ trợ: %s" % cmd)
    if len(cur) > 1:
        paths.append(cur)
    return paths


# Bảng màu nhấn được phép giữ nguyên từ file SVG (ngoài bảng này -> màu mực của theme)
SVG_PALETTE = {"#d6582c", "#c83a30", "#349654", "#3a6fd0"}
SVG_DIR = os.path.join(_ASSETS, "svg")


def _hex(c):
    """'#D6582C' / '#abc' -> (r, g, b); không hợp lệ -> None."""
    c = (c or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", c):
        c = "#" + "".join(ch * 2 for ch in c[1:])
    if not re.fullmatch(r"#[0-9a-f]{6}", c):
        return None
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def svg_viewbox(path):
    """(minx, miny, w, h) của viewBox; thiếu viewBox thì lấy width/height, mặc định 24x24."""
    root = ET.parse(path).getroot()
    vb = root.get("viewBox")
    if vb:
        v = [float(n) for n in re.split(r"[\s,]+", vb.strip())]
        return v[0], v[1], v[2], v[3]
    w = float(re.sub(r"[^\d.]", "", root.get("width", "24")) or 24)
    h = float(re.sub(r"[^\d.]", "", root.get("height", "24")) or 24)
    return 0.0, 0.0, w, h


def svg_elements(path):
    """Đọc file SVG -> list dict {"pts", "color", "fill", "sw"} theo thứ tự trong file.

    color: màu nét nếu thuộc SVG_PALETTE, ngược lại None (= dùng màu mực).
    fill: màu tô từ thuộc tính data-fill (chỉ áp cho nét khép kín), None nếu không có.
    sw: stroke-width của phần tử (kế thừa từ thẻ cha), None nếu không ghi.
    """
    root = ET.parse(path).getroot()
    out = []

    def walk(el, inh):
        tag = el.tag.split("}")[-1]
        st = dict(inh)
        for k in ("stroke", "stroke-width"):
            if el.get(k) is not None:
                st[k] = el.get(k)
        if tag in ("defs", "title", "desc", "metadata", "style"):
            return
        if st.get("stroke") == "none" and not el.get("data-fill"):
            for ch in el:
                walk(ch, st)
            return                          # khung trong suốt 24x24 của Tabler
        g = lambda k: float(el.get(k, 0))  # noqa: E731
        polys = []
        if tag == "path":
            polys = parse_path(el.get("d", ""))
        elif tag == "circle":
            polys = [ellipse_path(g("cx"), g("cy"), g("r"), g("r"), -90, 270, n=max(24, int(g("r") * 1.3)))]
        elif tag == "ellipse":
            polys = [ellipse_path(g("cx"), g("cy"), g("rx"), g("ry"), -90, 270,
                                  n=max(24, int(max(g("rx"), g("ry")) * 1.3)))]
        elif tag == "line":
            polys = [[(g("x1"), g("y1")), (g("x2"), g("y2"))]]
        elif tag == "rect":
            polys = [round_rect_path(g("x"), g("y"), g("width"), g("height"), g("rx"), step=1.0)]
        elif tag in ("polyline", "polygon"):
            nums = [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)", el.get("points", ""))]
            pts = list(zip(nums[0::2], nums[1::2]))
            if tag == "polygon" and pts:
                pts.append(pts[0])
            polys = [pts]
        fill = _hex(el.get("data-fill"))
        # Hình có nền tô luôn viền mực (viền màu trên nền pastel cùng tông trông nhạt, mảnh hơn mọi hình
        # khác); màu nhấn chỉ giữ cho nét chi tiết không tô (tia sáng, dấu tick, hơi nóng...).
        color = (_hex(st.get("stroke")) if (st.get("stroke") or "").lower() in SVG_PALETTE and not fill
                 else None)
        try:
            sw = float(st["stroke-width"]) if st.get("stroke-width") else None
        except ValueError:
            sw = None
        for p in polys:
            if len(p) > 1:
                out.append({"pts": p, "color": color, "fill": fill if len(p) > 2 else None, "sw": sw})
        for ch in el:
            walk(ch, st)

    walk(root, {})
    return out


def svg_strokes(path):
    """Đọc file SVG (Tabler outline) -> list nét trong hệ toạ độ viewBox."""
    return [e["pts"] for e in svg_elements(path)]


def _area(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:]))) / 2.0


def build_icon(spec, x, y, rng, theme, width, amp, fc, font):
    """Icon Tabler, (x, y) là góc trên-trái, size là cạnh khung (px). "fill": tô nền nét khép kín lớn nhất."""
    size = float(spec.get("size", 200))
    k = size / 24.0
    strokes = []
    for p in svg_strokes(fetch_icon(spec["name"])):
        pts = _resample([(x + px * k, y + py * k) for px, py in p], step=8.0)
        closed = len(p) > 2 and math.dist(p[0], p[-1]) < 1e-6
        jit = hand_polyline(pts, rng, amp=amp * 0.45)
        if closed:
            jit[-1] = jit[0]
        st = Stroke(jit, width=width, color=fc)
        st.fill_pts = pts if closed else None          # đánh dấu nét khép kín (để chọn nét tô)
        strokes.append(st)
    fill = _fill(spec)
    cands = [st for st in strokes if st.fill_pts]
    if fill and cands:
        big = max(cands, key=lambda st: _area(st.pts))
        big.fill = fill
    for st in strokes:
        st.fill_pts = None
    end = _chain(strokes, gap=0.03)
    return strokes, _label(spec, x + size / 2, y + size * 0.96 + 8, end, fc, font)


BUILDERS["icon"] = build_icon


# ----------------------------------------------------------------- hình SVG vẽ tay (assets/svg)
def svg_asset(name):
    """Đường dẫn assets/svg/<name>.svg (thư viện hình nét vẽ tay, chạy offline)."""
    if not re.fullmatch(r"[a-z0-9-]+", name or ""):
        raise ValueError("Tên hình SVG không hợp lệ: %r" % name)
    path = os.path.join(SVG_DIR, name + ".svg")
    if not os.path.exists(path):
        have = sorted(f[:-4] for f in os.listdir(SVG_DIR) if f.endswith(".svg")) if os.path.isdir(SVG_DIR) else []
        raise ValueError("Không có hình SVG '%s'. Có sẵn: %s" % (name, ", ".join(have)))
    return path


def build_svg(spec, x, y, rng, theme, width, amp, fc, font):
    """Hình nét từ assets/svg/<name>.svg; (x, y) góc trên-trái, co giãn đều theo w (hoặc h).

    Giữ màu nét nhấn (cam/đỏ/xanh lá/xanh dương) ghi trong file; nét khác dùng màu
    "color" của spec hoặc màu mực. Nét có data-fill được tô nền khi vẽ xong.
    """
    path = svg_asset(spec["name"])
    vx, vy, vw, vh = svg_viewbox(path)
    if spec.get("h") and not spec.get("w"):
        k = float(spec["h"]) / vh
    else:
        k = float(spec.get("w", 240)) / vw
    w, h = vw * k, vh * k
    els = svg_elements(path)
    sws = sorted(e["sw"] for e in els if e["sw"])
    base_sw = sws[len(sws) // 2] if sws else None          # độ dày "chuẩn" = trung vị trong file
    use_fill = spec.get("fill_svg", True)
    speed = DRAW_SPEED * max(1.0, w / 240.0) ** 0.6
    strokes = []
    for e in els:
        pts = [(x + (px - vx) * k, y + (py - vy) * k) for px, py in e["pts"]]
        n = len(pts)
        if path_length(pts) < 3.0:                           # chấm nhỏ: chạm bút một cái
            st = Stroke([pts[0], (pts[0][0] + 0.6, pts[0][1] + 0.3)], dur=0.06)
        else:
            pts = _resample(pts, step=8.0)
            closed = n > 2 and math.dist(e["pts"][0], e["pts"][-1]) < 1e-6
            jit = hand_polyline(pts, rng, amp=amp * 0.25)            # rung nhẹ: nét gọn, vẫn ra chất vẽ tay
            if closed:
                jit[-1] = jit[0]                              # giữ nét khép kín sau khi rung tay
            st = Stroke(jit)
            # nét chi tiết ngắn (khung cửa sổ, nút...) không ăn trọn 0,18 s tối thiểu mỗi nét; hình to thì
            # tay vẽ nhanh hơn (đường dài), để hình 300–400 px không mất gấp đôi thời gian hình 240 px
            st.dur = max(st.length / speed, 0.08)
        rel = (e["sw"] / base_sw) if (e["sw"] and base_sw) else 1.0
        st.width = width * max(0.6, min(1.8, rel))
        st.color = e["color"] or fc
        if use_fill and e["fill"]:
            st.fill = e["fill"]
        strokes.append(st)
    # "fill" của spec (vd. house/heart dựng từ SVG): đổi màu nền của mảng tô lớn nhất
    override = _fill(spec)
    filled = [st for st in strokes if st.fill]
    if override and filled:
        max(filled, key=lambda st: _area(st.pts)).fill = override
    end = _chain(strokes, gap=0.03)
    return strokes, _label(spec, x + w / 2, y + h + 12, end, fc, font)


def path_length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


BUILDERS["svg"] = build_svg


# ----------------------------------------------------------------- ảnh màu (raster_draw)
def build_image(spec, x, y, rng, theme, width, amp, fc, font):
    """Ảnh PNG/JPG vẽ kiểu dòng nét: lên nét mực rồi tô màu (xem raster_draw.py).
    Import muộn để engine không cần numpy khi cảnh không có ảnh."""
    import raster_draw
    return raster_draw.build_image(spec, x, y, rng, theme, width, amp, fc, font)


BUILDERS["image"] = build_image
