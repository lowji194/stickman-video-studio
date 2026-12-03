# -*- coding: utf-8 -*-
"""
手绘图元引擎
============
把 shot.json 里的图元定义，编译成「带手绘抖动的笔画序列」，并支持
按进度 t（0..1）逐笔绘制 —— 这是逐笔动画的基础。

坐标一律使用 1080x1920 逻辑像素（竖版）。渲染时按 S 倍超采样后缩小，
从而得到抗锯齿的手绘线条。

图元类型
--------
  title     标题文字 + 手绘下划线
  text      正文文字
  box       圆角框 + 框内文字
  arrow     带箭头直线
  line      普通直线（可 dashed，可带中点标签）
  group     虚线分组框 + 左上角标签
  dot       手画圆点 + 可选标签
  scatter   散点图 / 向量空间（整张图算一个图元，内部点依次亮起）
  cylinder  数据库圆柱
  bars      一排竖条，表示「一串数字」即向量的分量

每个图元可带 "cue" 字段 —— 一个词，用于在配音里定位它的出场时刻。
Xem references/thu-vien-hinh.md.
"""
import math
import os
import random
from stickman_style import ARM_POSES, POSES

from PIL import Image, ImageChops, ImageDraw, ImageFont

TAU = math.pi * 2

# ---- 手绘节奏基准（逻辑像素/秒、秒/字）----
# 750 px/s 约等于「一笔画完一个 320x140 的框要 1.2 秒」，是看着舒服的板书速度。
DRAW_SPEED = 780.0
CHAR_SPEED = 0.125
MIN_STROKE = 0.18
MIN_TEXT = 0.22
TIP_MIN_STROKE = 18.0   # px logic: nét ngắn hơn không kéo bút chì theo
FILL_FADE = 0.25        # giây: nền pastel hiện dần sau khi nét viền khép lại (không bật phụt ra trong 1 khung)


# ----------------------------------------------------------------- 主题
THEMES = {
    "ink": {
        "bg": (250, 247, 242),
        "ink": (32, 32, 34),
        "accent": (13, 72, 206),
        "muted": (122, 130, 146),
        "box_fill": (231, 238, 252),
        "box_line": (13, 72, 206),
        "warn": (176, 58, 48),
        "line": (72, 78, 90),
    },
    # Bản Việt: nền giấy ấm, nét than chì, nhấn cam (giống kiểu video kể chuyện người que)
    "vi": {
        "bg": (247, 243, 235),
        "ink": (40, 40, 42),
        "accent": (214, 88, 44),
        "muted": (128, 128, 132),
        "box_fill": (250, 238, 180),
        "box_line": (40, 40, 42),
        "warn": (200, 58, 48),
        "line": (60, 60, 64),
        "green": (52, 150, 84),
    },
}

_FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "assets", "fonts")

# MỘT font cho mọi chữ trên trang vẽ (tiêu đề, nhãn, số): Itim — nét viết tay nhưng chữ số rõ ràng, đủ dấu tiếng
# Việt. Trước đây chữ dùng Patrick Hand còn số / từ khoá dùng Be Vietnam Pro ("font": "sans") nên một trang lẫn
# nhiều kiểu chữ, chữ số Patrick Hand (4 hở, 7 gạch ngang) khó đọc.
CANVAS_FONT = os.path.join(_FONT_DIR, "Itim-Regular.ttf")
# Itim rộng hơn Patrick Hand ~22% ở cùng cỡ: thu nhỏ một chút để bố cục cũ (toạ độ, cỡ chữ Claude chọn) không tràn
FONT_SIZE_SCALE = {CANVAS_FONT: 0.9}

FONT_CANDIDATES = [
    CANVAS_FONT,
    os.path.join(_FONT_DIR, "PatrickHand-Regular.ttf"),   # chữ viết tay, có dấu tiếng Việt
    r"C:\Windows\Fonts\STXINGKA.TTF",
    r"C:\Windows\Fonts\STKAITI.TTF",
    r"C:\Windows\Fonts\simkai.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]

# Bí danh font của từng phần tử ("font": "sans" / "hand" … trong kịch bản cũ): đều về CANVAS_FONT để cả trang
# chỉ một kiểu chữ.
FONT_ALIASES = {name: [CANVAS_FONT] for name in ("sans", "hand", "hei", "kai")}


def resolve_font(name):
    """把字体别名或绝对路径解析成可用路径；解析不到返回 None（用默认字体）。"""
    if not name:
        return None
    if os.path.exists(str(name)):
        return str(name)
    for p in FONT_ALIASES.get(str(name).lower(), []):
        if os.path.exists(p):
            return p
    return None


def pick_font(explicit=None):
    """返回可用的中文字体路径（优先手写体）。"""
    cands = ([explicit] if explicit else []) + FONT_CANDIDATES
    for p in cands:
        if p and os.path.exists(p):
            return p
    raise FileNotFoundError("找不到可用中文字体，请用 --font 指定")


class Fonts(object):
    """按 (字体路径, 逻辑字号) 缓存 TrueType 字体对象。"""

    def __init__(self, path):
        self.path = path
        self._cache = {}

    def get(self, size, scale=1.0, path=None):
        p = path or self.path
        key = (p, int(round(size * scale * FONT_SIZE_SCALE.get(p, 1.0))))
        if key not in self._cache:
            self._cache[key] = ImageFont.truetype(p, key[1])
        return self._cache[key]

    def measure(self, text, size, scale=1.0, path=None):
        f = self.get(size, scale, path)
        return f.getlength(text)


# ----------------------------------------------------------------- 手绘抖动
def hand_line(p0, p1, rng, amp=1.2, step=16.0, waves=1.7):
    """一条带手抖的直线：端点严格固定，中段按正弦包络抖动。"""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return [p0, p1]
    nx, ny = -dy / length, dx / length          # 单位法向
    n = max(2, int(length / step))
    phase = rng.uniform(0.0, TAU)
    out = []
    for i in range(n + 1):
        t = i / float(n)
        env = math.sin(math.pi * t) ** 0.7      # 两端收，中段鼓
        off = rng.uniform(-amp, amp) * env
        off += math.sin(t * math.pi * waves + phase) * amp * 0.55 * env
        out.append((x0 + dx * t + nx * off, y0 + dy * t + ny * off))
    return out


def hand_polyline(points, rng, amp=1.1):
    """对已有折线逐点加手抖（用于闭合路径，首尾点保持不动）。"""
    n = len(points)
    if n < 3:
        return list(points)
    out = []
    for i, (x, y) in enumerate(points):
        if i == 0 or i == n - 1:
            out.append((x, y))
            continue
        px, py = points[i - 1]
        qx, qy = points[i + 1]
        tx, ty = qx - px, qy - py
        seg = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / seg, tx / seg
        env = math.sin(math.pi * i / float(n - 1)) ** 0.7
        off = rng.uniform(-amp, amp) * env
        out.append((x + nx * off, y + ny * off))
    return out


# ----------------------------------------------------------------- 几何
def _seg_points(p0, p1, step=16.0):
    length = math.dist(p0, p1)
    n = max(1, int(length / step))
    return [(p0[0] + (p1[0] - p0[0]) * i / float(n),
             p0[1] + (p1[1] - p0[1]) * i / float(n)) for i in range(n + 1)]


def _arc_points(cx, cy, r, a0, a1, n=9):
    """角度制，屏幕坐标（y 轴向下）。"""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / float(n))),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / float(n))))
            for i in range(n + 1)]


def near_circle(cx, cy, r, rng, amp=1.0, start=-95.0, sweep=330.0, n=14):
    """手绘近似圆：留一个小缺口、半径轻微起伏，像人手随手画的圈。

    用于散点图的「点」。缺口让每个点看起来是独立画的，而不是机器印的。
    """
    # Vòng tròn mượt: đủ điểm (~6 px một đoạn, không lộ cạnh đa giác); độ méo tay là sóng tần số thấp
    # (bán kính phồng/xẹp nhẹ 2–3 nhịp quanh vòng) thay vì nhiễu ngẫu nhiên từng đỉnh (làm vòng móp méo).
    n = max(n, int(abs(sweep) / 360.0 * TAU * r / 6.0))
    p1, p2 = rng.uniform(0.0, TAU), rng.uniform(0.0, TAU)
    pts = []
    for i in range(n + 1):
        a = math.radians(start + sweep * i / float(n))
        rr = r * (1.0 + amp * (0.012 * math.sin(2 * a + p1) + 0.008 * math.sin(3 * a + p2)))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def ellipse_path(cx, cy, rx, ry, a0=0.0, a1=360.0, n=18, rng=None, amp=1.0):
    """椭圆弧 / 整圈（角度制，屏幕坐标 y 向下）。

    a0=180 -> a1=0 得到下凸弧；a0=180 -> a1=360 得到上凸弧。
    给 rng 会加轻微起伏，用于圆柱口的「手画椭圆」质感。
    """
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / float(n))
        jx = rng.uniform(-amp, amp) if rng else 0.0
        jy = rng.uniform(-amp, amp) if rng else 0.0
        pts.append((cx + rx * math.cos(a) + jx, cy + ry * math.sin(a) + jy))
    return pts


def round_rect_path(x, y, w, h, r, step=16.0):
    """圆角矩形闭合路径（顺时针），返回点列。"""
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    if r < 1.0:
        pts = _seg_points((x, y), (x + w, y), step)
        pts += _seg_points((x + w, y), (x + w, y + h), step)[1:]
        pts += _seg_points((x + w, y + h), (x, y + h), step)[1:]
        pts += _seg_points((x, y + h), (x, y), step)[1:]
        return pts
    pts = []
    pts += _arc_points(x + r, y + r, r, 180, 270)                      # 左上角
    pts += _seg_points((x + r, y), (x + w - r, y), step)[1:]           # 上边
    pts += _arc_points(x + w - r, y + r, r, 270, 360)[1:]              # 右上角
    pts += _seg_points((x + w, y + r), (x + w, y + h - r), step)[1:]   # 右边
    pts += _arc_points(x + w - r, y + h - r, r, 0, 90)[1:]             # 右下角
    pts += _seg_points((x + w - r, y + h), (x + r, y + h), step)[1:]   # 下边
    pts += _arc_points(x + r, y + h - r, r, 90, 180)[1:]               # 左下角
    pts += _seg_points((x, y + h - r), (x, y + r), step)[1:]           # 左边
    pts.append(pts[0])                                                 # 闭合
    return pts


def dashed_path(points, dash=18.0, gap=12.0):
    """把点列切成虚线，返回多段点列。"""
    segs = []
    carry = 0.0
    drawing = True
    cur = [points[0]]
    for i in range(1, len(points)):
        p0, p1 = points[i - 1], points[i]
        seg_len = math.dist(p0, p1)
        consumed = 0.0
        while consumed < seg_len - 1e-9:
            remain = (dash if drawing else gap) - carry
            take = min(remain, seg_len - consumed)
            consumed += take
            carry += take
            f = consumed / seg_len if seg_len else 0.0
            pt = (p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f)
            if drawing:
                cur.append(pt)
            if carry >= (dash if drawing else gap) - 1e-9:
                if drawing:
                    if len(cur) >= 2:
                        segs.append(cur)
                    cur = []
                else:
                    cur = [pt]
                carry = 0.0
                drawing = not drawing
    if drawing and len(cur) >= 2:
        segs.append(cur)
    return segs


# ----------------------------------------------------------------- 数据结构
class Stroke(object):
    """一条笔画。delay/dur 相对元素起点，用于控制笔画顺序。"""

    __slots__ = ("pts", "width", "color", "delay", "dur", "fill", "fill_pts", "_cum")

    def __init__(self, pts, width=3.0, color=None, delay=0.0, dur=0.0, fill=None, fill_pts=None):
        self.pts = pts
        self.width = width          # <= 0: nét chỉ để tô nền, không vẽ viền
        self.color = color
        self.delay = delay
        self.dur = dur
        self.fill = fill        # màu tô (r,g,b) cho nét khép kín; tô khi nét vẽ xong, nằm dưới nét
        self.fill_pts = fill_pts    # đa giác tô riêng (mặc định = pts); lệch nhẹ khỏi viền như tô màu tay
        self._cum = None

    @property
    def cum(self):
        if self._cum is None:
            c = [0.0]
            for i in range(1, len(self.pts)):
                c.append(c[-1] + math.dist(self.pts[i - 1], self.pts[i]))
            self._cum = c
        return self._cum

    @property
    def length(self):
        return self.cum[-1]


class TextRun(object):
    """一段文字。per_char=True 时逐字出现（模拟书写）。
    font 为该段文字的字体路径覆盖（None = 用镜头默认字体）。"""

    __slots__ = ("text", "x", "y", "size", "color", "align",
                 "per_char", "wobble", "delay", "dur", "font")

    def __init__(self, text, x, y, size=34, color=None, align="left",
                 per_char=True, wobble=True, delay=0.0, dur=0.0, font=None):
        self.text = text
        self.x = x
        self.y = y
        self.size = size
        self.color = color
        self.align = align
        self.per_char = per_char
        self.wobble = wobble
        self.delay = delay
        self.dur = dur
        self.font = font


def stroke_dur(st):
    """一条笔画的绘制时长。显式指定优先，否则按长度/手绘速度推算。"""
    return st.dur if st.dur else max(st.length / DRAW_SPEED, MIN_STROKE)


def text_dur(tr):
    """一段文字的入场时长。显式指定优先，否则按字数推算。"""
    n = len(tr.text) if tr.per_char else 1
    return tr.dur if tr.dur else max(n * CHAR_SPEED, MIN_TEXT)


class Element(object):
    __slots__ = ("kind", "strokes", "texts", "cue", "spec")

    def __init__(self, kind, strokes, texts, cue=None, spec=None):
        self.kind = kind
        self.strokes = strokes
        self.texts = texts
        self.cue = cue
        self.spec = spec or {}

    def duration(self):
        """本元素画完所需时长（秒）—— 与 element_progress 用同一套口径。"""
        total = 0.0
        for st in self.strokes:
            total = max(total, st.delay + stroke_dur(st) + (FILL_FADE if st.fill else 0.0))
        for tr in self.texts:
            total = max(total, tr.delay + text_dur(tr))
        return max(total, 0.35)


# ----------------------------------------------------------------- 图元编译
def _labeled_box(x, y, w, h, r, rng, theme, width, amp, fill=True):
    """圆角框：闭合路径一笔画完 + 可选填充。"""
    path = round_rect_path(x, y, w, h, r)
    jittered = hand_polyline(path, rng, amp=amp)
    strokes = []
    if fill:
        strokes.append(Stroke(jittered, width=width, color=theme["box_line"]))
    else:
        strokes.append(Stroke(jittered, width=width, color=theme["box_line"]))
    return strokes, jittered


def _chain(strokes, start=0.0, gap=0.04):
    """Cho các nét vẽ nối tiếp nhau như một tay đang vẽ; trả về thời điểm kết thúc."""
    t = start
    for st in strokes:
        st.delay = t
        t += stroke_dur(st) + gap
    return t


def _dot(p, width, color):
    """Một chấm nhỏ (mắt người que) = nét cực ngắn, đầu tròn."""
    return Stroke([p, (p[0] + 0.6, p[1] + 0.3)], width=width, color=color, dur=0.06)


# ----------------------------------------------------------------- độ dày nét, cỡ chữ, mũi tên
# Kích thước mặc định (w, h) của các loại vẽ bằng code, để tính độ dày nét khi spec không ghi w/h.
_DEFAULT_WH = {
    "house": (260, 240), "bubble": (320, 120), "chart": (360, 220), "stairs": (320, 260),
    "doc": (380, 260), "plane": (240, 100), "motorbike": (280, 160), "heart": (140, 140),
    "money": (260, 130), "calendar": (220, 200), "pin": (70, 100), "box": (240, 110),
    "checklist": (420, 520), "svg": (240, 200), "group": (400, 300), "cylinder": (280, 300),
    "bars": (600, 200), "scatter": (700, 560),
}


def base_width(kind, spec):
    """Độ dày nét mặc định (px logic) theo cỡ phần tử: hình to nét đậm hơn, cùng tầm với nét chữ Itim.

    Trước đây mọi nét là 3,2 px cố định (≈2,7 px sau khi thu khung 9:16), mảnh như sợi chỉ cạnh chữ tiêu đề
    nét ~10 px. Mục tiêu: 4–6 px trên video. spec["width"] ghi tay vẫn được ưu tiên (xem build_element)."""
    if kind == "stick":
        return max(4.8, min(7.2, float(spec.get("h", 300)) * 0.015))
    if kind in ("title", "text"):
        return 5.0
    if kind in ("arrow", "line"):
        L = math.hypot(float(spec.get("x2", 0) or 0) - float(spec.get("x", 0) or 0),
                       float(spec.get("y2", 0) or 0) - float(spec.get("y", 0) or 0))
        return max(4.8, min(6.4, 4.4 + L * 0.004))
    if kind in ("clock", "spiral", "dot"):
        size = 2 * float(spec.get("r", 90))
    elif kind == "icon":
        size = float(spec.get("size", 200))
    else:
        dw, dh = _DEFAULT_WH.get(kind, (240, 200))
        w = float(spec.get("w") or dw)
        h = float(spec.get("h") or (dh if not spec.get("w") else w * dh / float(dw)))
        size = math.sqrt(max(w, 1.0) * max(h, 1.0))
    return max(4.6, min(7.2, 3.4 + size * 0.008))


_MEASURE = {}


def fit_size(text, max_w, max_h, lo=30, hi=160):
    """Cỡ chữ (logic) lớn nhất để `text` vừa max_w × max_h, đo bằng chính font vẽ (Itim, kể cả hệ số
    FONT_SIZE_SCALE) thay vì ước lượng bề rộng trung bình — chữ hoa / chữ rộng không còn chạm mép khung."""
    text = str(text or "")
    if not text:
        return int(max(lo, min(hi, max_h)))
    try:
        fp = pick_font()
        if fp not in _MEASURE:
            _MEASURE[fp] = ImageFont.truetype(fp, int(round(100 * FONT_SIZE_SCALE.get(fp, 1.0))))
        w100 = max(1.0, _MEASURE[fp].getlength(text))
    except (OSError, FileNotFoundError):
        w100 = max(1, len(text)) * 46.0
    return int(max(lo, min(hi, max_h, 100.0 * max_w / w100)))


def arrow_head(tip, ang, head, width, color, rng, delay=0.0, angle=30.0, dur=0.14):
    """Đầu mũi tên một nét liền: ngạnh trái -> mũi -> ngạnh phải (góc nhọn có khớp tròn, không hở).
    ang: hướng của thân mũi tên tại mũi (radian)."""
    barbs = []
    for s_ in (1, -1):
        b = ang + math.pi + s_ * math.radians(angle)
        barbs.append((tip[0] + head * math.cos(b), tip[1] + head * math.sin(b)))
    pts = hand_line(barbs[0], tip, rng, amp=0.35, step=8)
    pts += hand_line(tip, barbs[1], rng, amp=0.35, step=8)[1:]
    return Stroke(pts, width=width * 1.1, color=color, delay=delay, dur=dur)


def head_size(length, spec=None):
    """Cỡ đầu mũi tên theo chiều dài thân (spec["head"] ghi tay được ưu tiên)."""
    if spec and spec.get("head"):
        return float(spec["head"])
    return max(24.0, min(52.0, 0.11 * length))


# Tư thế tay: (khuỷu, bàn tay) tính theo bội số chiều cao H, gốc ở vai, viết cho tay trái (dx âm).
# Cánh tay là một đường cong mềm đi qua khuỷu (không gập góc như robot).
_ARM_POSES = {
    "down": ((-0.075, 0.13), (-0.12, 0.25)),
    "up": ((-0.17, -0.05), (-0.25, -0.17)),
    "hips": ((-0.15, 0.09), (-0.06, 0.20)),
    "shrug": ((-0.14, 0.06), (-0.20, -0.04)),
    "forward": ((-0.11, 0.11), (-0.23, 0.06)),
    "point": ((-0.15, -0.015), (-0.29, -0.035)),
    "wave": ((-0.2, -0.02), (-0.25, -0.17)),
}
_ARM_PRESETS = {                      # arms -> (tay trái, tay phải)
    "down": ("down", "down"), "up": ("up", "up"), "hips": ("hips", "hips"),
    "shrug": ("shrug", "shrug"), "hold": ("down", "forward"),
    "wave": ("down", "wave"), "point": ("down", "point"),
}
_ARM_POSES.update(ARM_POSES)
PAPER_FILL = (255, 255, 255)
PHONE_FILL = (64, 66, 74)
SCREEN_FILL = (214, 228, 248)


def _curve_through(p0, pm, p1, n=12):
    """Đường cong bậc 2 đi qua p0, pm (ở giữa) và p1."""
    c = (2 * pm[0] - (p0[0] + p1[0]) / 2.0, 2 * pm[1] - (p0[1] + p1[1]) / 2.0)
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1 - t
        out.append((u * u * p0[0] + 2 * u * t * c[0] + t * t * p1[0],
                    u * u * p0[1] + 2 * u * t * c[1] + t * t * p1[1]))
    return out


def _closed(pts, rng, amp):
    """Rung tay cho đa giác khép kín, giữ điểm cuối trùng điểm đầu."""
    jit = hand_polyline(pts, rng, amp=amp)
    jit[-1] = jit[0]
    return jit


def _build_stick(spec, x, y, rng, theme, width, amp, fc, font_override):
    """Người que kiểu video giải thích: đầu to (30% chiều cao), mặt rõ (mắt, lông mày theo mood, miệng),
    thân ngắn, tay cong mềm, đạo cụ có tô nền nằm trong tay.

    x = tâm ngang, y = đỉnh đầu, h = chiều cao. mood, arms, prop, tie, text như cũ; thêm point_to
    ("left"/"right", hướng chỉ tay khi arms = point), tie_color, fill (tô mặt)."""
    H = float(spec.get("h", 300))
    r = H * (0.17 if spec.get("style") == "story" else 0.15)
    cx, cy = x, y + r
    cx += float(spec.get("_head_dx", 0))
    cy += float(spec.get("_head_dy", 0))
    w = width
    strokes = [Stroke(near_circle(cx, cy, r, rng, amp=amp * 0.6, start=-100, sweep=364), width=w, color=fc)]
    if spec.get("style")=="story":
        strokes[0].fill=(255,253,247)

    # --- mặt
    mood = spec.get("mood", "happy")
    mood_group = {"worried":"sad","thinking":"neutral","confused":"surprised","suspicious":"angry",
                  "scared":"surprised","tired":"sad","bored":"neutral","excited":"happy",
                  "proud":"happy","embarrassed":"sad","crying":"sad","laughing":"happy",
                  "relieved":"happy","determined":"angry","disappointed":"sad"}.get(mood,mood)
    er = max(w * 1.5, H * 0.026)
    ey = cy - r * 0.04
    for s_ in (-1, 1):
        ex = cx + s_ * r * 0.36
        if spec.get("_blink") or mood in ("tired","bored","relieved"):
            strokes.append(Stroke([(ex-r*.12,ey),(ex+r*.12,ey)],width=w*.85,color=fc,dur=.07))
        else:
            strokes.append(_dot((ex, ey), er*(1.25 if mood in ("scared","excited") else 1), fc))
    bw = w * 0.85
    for s_ in (-1, 1):
        ox = cx + s_ * r * 0.36
        if mood_group == "angry":          # đầu trong cụp xuống
            brow = [(ox + s_ * r * 0.22, ey - r * 0.40), (ox - s_ * r * 0.16, ey - r * 0.22)]
        elif mood_group == "sad":          # đầu trong nhướn lên
            brow = [(ox + s_ * r * 0.22, ey - r * 0.24), (ox - s_ * r * 0.16, ey - r * 0.38)]
        elif mood_group == "surprised":    # cung cao
            brow = _arc_points(ox, ey - r * 0.22, r * 0.18, 200, 340, n=8)
        else:
            brow = None
        if brow:
            pts = brow if len(brow) > 2 else hand_line(brow[0], brow[1], rng, amp=0.25, step=5)
            strokes.append(Stroke(pts, width=bw, color=fc, dur=0.07))
    if mood_group == "sad":
        mouth = _arc_points(cx, cy + r * 0.80, r * 0.36, 220, 320, n=10)
    elif mood_group == "angry":
        mouth = _arc_points(cx, cy + r * 0.86, r * 0.42, 235, 305, n=10)
    elif mood_group == "surprised":
        mouth = ellipse_path(cx, cy + r * 0.46, r * 0.15, r * 0.2, -90, 270, n=18)
    elif mood_group == "neutral":
        mouth = hand_line((cx - r * 0.24, cy + r * 0.46), (cx + r * 0.24, cy + r * 0.46), rng, amp=0.3, step=6)
    else:
        mouth = _arc_points(cx, cy + r * 0.12, r * 0.42, 28, 152, n=12)
    if mood in ("thinking","suspicious","confused","bored"):
        mouth = [(cx-r*.23,cy+r*.46),(cx+r*.20,cy+r*(.39 if mood!="bored" else .46))]
    elif mood in ("laughing","excited") or spec.get("_mouth_open"):
        mouth = ellipse_path(cx,cy+r*.43,r*.25,r*.16,-90,270,n=18)
    elif mood == "determined":
        mouth=[(cx-r*.23,cy+r*.49),(cx+r*.23,cy+r*.43)]
    elif mood == "disappointed":
        mouth=[(cx-r*.24,cy+r*.53),(cx-r*.06,cy+r*.38),(cx+r*.24,cy+r*.45)]
    elif mood == "embarrassed":
        mouth=[(cx-r*.11,cy+r*.47),(cx+r*.11,cy+r*.47)]
    elif mood == "proud":
        mouth = [(cx-r*.22,cy+r*.45),(cx,cy+r*.51),(cx+r*.26,cy+r*.31)]
    strokes.append(Stroke(mouth, width=w * 0.9, color=fc))
    if mood in ("crying","worried","scared","embarrassed"):
        for side in ((-1,1) if mood=="crying" else (1,)):
            tx=cx+side*r*.43; ty=ey+r*.17
            strokes.append(Stroke([(tx,ty),(tx-r*.08,ty+r*.24),(tx,ty+r*.34),(tx+r*.08,ty+r*.24),(tx,ty)],width=w*.55,color=(85,150,190),fill=(178,218,237),dur=.10))
    if mood in ("embarrassed","excited","relieved"):
        for side in (-1,1):
            bx=cx+side*r*.62
            strokes.append(Stroke([(bx-r*.08,ey+r*.20),(bx+r*.08,ey+r*.22)],width=w*.75,color=(219,126,112),dur=.06))
    if mood in ("confused","thinking","suspicious","proud","determined"):
        ox=cx+r*.36
        strokes.append(Stroke([(ox-r*.18,ey-r*.30),(ox+r*.20,ey-r*(.45 if mood in ("thinking","proud") else .19))],width=w*.65,color=fc,dur=.06))
    hair=spec.get("hair","none")
    if hair not in ("none","bald"):
        coords={
          "short":[(-.82,-.50),(-.65,-.88),(-.35,-.98),(0,-.98),(.40,-.92),(.80,-.52)],
          "side_part":[(-.88,-.45),(-.72,-.87),(-.35,-1.02),(.16,-.98),(.68,-.75),(.85,-.40),(.35,-.72),(-.1,-.58),(-.38,-.77),(-.88,-.45)],
          "curly":[(-.84,-.42),(-.91,-.72),(-.65,-.92),(-.39,-.75),(-.13,-1.02),(.14,-.78),(.40,-.99),(.68,-.72),(.85,-.42)],
          "bob":[(-.94,.25),(-1,-.35),(-.75,-.83),(0,-1),(.75,-.83),(1,-.35),(.94,.25)],
          "long":[(-1,1.05),(-1,-.45),(-.65,-.88),(0,-1),(.65,-.88),(1,-.45),(1,1.05)],
          "bun":[(-.82,-.42),(-.60,-.9),(-.18,-.97),(0,-1.17),(.18,-.97),(.60,-.9),(.82,-.42)],
        }.get(hair,[])
        if coords:
            hp=[(cx+dx*r,cy+dy*r) for dx,dy in coords]
            strokes.append(Stroke(hp,width=w*1.6,color=fc,fill=fc if hair=="side_part" else None,dur=.20))
    if spec.get("glasses"):
        for side in (-1,1):
            ex=cx+side*r*.36
            strokes.append(Stroke(ellipse_path(ex,ey,r*.26,r*.20,0,360,n=16),width=w*.65,color=fc,dur=.11))
        strokes.append(Stroke([(cx-r*.10,ey),(cx+r*.10,ey)],width=w*.6,color=fc,dur=.05))


    # --- thân
    neck_y = y + 2 * r
    torso_x = x
    cx = torso_x
    sh = neck_y + H * 0.05
    pose = POSES.get(spec.get("pose"))
    stance = pose[2] if pose else "stand"
    sit = float(spec.get("_sit", 1 if stance=="sit" else .55 if stance in ("crouch","kneel") else 0))
    hip = (cx + (H*.05 if stance=="lean" else 0), y + H * (.62 + .08*sit))
    strokes.append(Stroke(hand_line((cx, neck_y), hip, rng, amp=amp * 0.5, step=14), width=w, color=fc))
    if spec.get("shirt"):
        shoulder=H*.10; hem=H*.07
        poly=[(cx-shoulder,sh),(cx+shoulder,sh),(hip[0]+hem,hip[1]-H*.04),(hip[0]-hem,hip[1]-H*.04),(cx-shoulder,sh)]
        col=spec.get("shirt_color") or (214,228,248)
        if not isinstance(col,(list,tuple)): col=(214,228,248)
        strokes.append(Stroke(poly,width=w*.75,color=fc,fill=tuple(col),dur=.18))
    if spec.get("tie"):
        tc = tuple(spec["tie_color"]) if spec.get("tie_color") else theme.get("accent", fc)
        n0 = neck_y + H * 0.004
        knot = [(cx - H * 0.022, n0), (cx + H * 0.022, n0), (cx + H * 0.012, n0 + H * 0.034),
                (cx - H * 0.012, n0 + H * 0.034), (cx - H * 0.022, n0)]
        blade = [(cx - H * 0.012, n0 + H * 0.034), (cx - H * 0.03, n0 + H * 0.16), (cx, n0 + H * 0.195),
                 (cx + H * 0.03, n0 + H * 0.16), (cx + H * 0.012, n0 + H * 0.034), (cx - H * 0.012, n0 + H * 0.034)]
        for poly in (blade, knot):
            strokes.append(Stroke(_closed(_resample_line(poly, 5.0), rng, 0.25), width=w * 0.6, color=fc,
                                  fill=tc, dur=0.12))

    # --- tay
    left, right = pose[:2] if pose else _ARM_PRESETS.get(spec.get("arms", "down"), ("down", "down"))
    if not pose and spec.get("arms") == "point" and spec.get("point_to") == "left":
        left, right = "point", "down"
    hands = []
    for side, pose in ((-1, left), (1, right)):
        (ex, ey_), (hx, hy) = _ARM_POSES.get(pose, _ARM_POSES["down"])
        mx = 1.0 if side < 0 else -1.0          # bảng viết cho tay trái; tay phải lật dấu x
        elbow = (cx + mx * ex * H, sh + ey_ * H)
        swing=float(spec.get("_arm_swing",0)) * side
        gesture=float(spec.get("_gesture",0)) if side==1 or spec.get("motion") in ("type","shrug") else 0
        hand = (cx + mx * hx * H + swing*H*.055, sh + hy*H + gesture*H*.045)
        elbow = (elbow[0]+swing*H*.025,elbow[1]+gesture*H*.025)
        hands.append(hand)
        pts = hand_polyline(_curve_through((cx, sh), elbow, hand, n=14), rng, amp=amp * 0.3)
        strokes.append(Stroke(pts, width=w, color=fc))
        if pose == "point":                     # nắm tay + ngón trỏ chìa ra theo hướng tay
            dx, dy = hand[0] - elbow[0], hand[1] - elbow[1]
            L = math.hypot(dx, dy) or 1.0
            ux, uy = dx / L, dy / L
            strokes.append(_dot(hand, w * 2.6, fc))                 # nắm tay đặc
            strokes.append(Stroke([hand, (hand[0] + ux * H * 0.05, hand[1] + uy * H * 0.05 - H * 0.004)],
                                  width=w * 0.8, color=fc, dur=0.06))

    # --- chân
    for s_ in (-1, 1):
        spread = .17 if stance in ("stride","wide") else .11
        stride=float(spec.get("_stride",0))*s_
        foot=(cx+s_*H*(spread+stride*.06),y+H-abs(stride)*H*.04)
        knee=((hip[0]+foot[0])/2+s_*H*.008,(hip[1]+foot[1])/2)
        if sit:
            knee=(hip[0]+s_*H*(.10+.11*sit),hip[1]+H*.035)
            foot=(knee[0],y+H-H*.08*sit)
        strokes.append(Stroke(hand_polyline(_curve_through(hip, knee, foot, n=12), rng, amp=amp * 0.3),
                              width=w, color=fc))
        if spec.get("style")=="story":
            strokes.append(Stroke([foot,(foot[0]+s_*H*.038,foot[1])],width=w,color=fc,dur=.06))

    # --- đạo cụ ở tay phải: vẽ sau tay nên phủ lên đầu tay như đang cầm
    prop = spec.get("prop")
    hx, hy = hands[1]
    if prop == "phone":
        pw, ph = H * 0.085, H * 0.15
        px, py = hx - pw * 0.35, hy - ph * 0.8
        strokes.append(Stroke(_closed(round_rect_path(px, py, pw, ph, pw * 0.22, step=6), rng, 0.3),
                              width=w * 0.85, color=fc, fill=PHONE_FILL, dur=0.2))
        inset = pw * 0.14
        strokes.append(Stroke(round_rect_path(px + inset, py + inset * 1.6, pw - 2 * inset, ph - inset * 3.4,
                                              2, step=6), width=0, fill=SCREEN_FILL, dur=0.05))
    elif prop == "paper":
        pw, ph = H * 0.17, H * 0.22
        px, py = hx - H * 0.04, hy - ph * 0.72
        strokes.append(Stroke(_closed(round_rect_path(px, py, pw, ph, 3, step=8), rng, 0.4),
                              width=w * 0.85, color=fc, fill=PAPER_FILL, dur=0.22))
        for i, frac in enumerate((0.78, 0.62, 0.7)):
            ly = py + ph * (0.25 + i * 0.22)
            strokes.append(Stroke(hand_line((px + pw * 0.15, ly), (px + pw * (0.15 + frac * 0.7), ly), rng,
                                            amp=0.4, step=8),
                                  width=w * 0.55, color=theme.get("line", fc), dur=0.08))
    elif prop in ("cash","card","book","bag"):
        pw,ph=H*.17,H*(.095 if prop in ("cash","card") else .15)
        px,py=hx-pw*.5,hy-ph*.65
        col={"cash":(189,219,180),"card":(173,202,230),"book":(239,205,152),"bag":(207,186,157)}[prop]
        strokes.append(Stroke(round_rect_path(px,py,pw,ph,4),width=w*.7,color=fc,fill=col,dur=.18))
        strokes.append(Stroke([(px+pw*.2,py+ph*.5),(px+pw*.8,py+ph*.5)],width=w*.55,color=fc,dur=.06))
    end = _chain(strokes, gap=0.015 if spec.get("style")=="story" else 0.03)

    texts = []
    if spec.get("text"):
        ts = int(spec.get("text_size") or max(36, min(64, H * 0.12)))   # tên dưới chân to theo cỡ người
        texts.append(TextRun(spec["text"], cx, y + H + 14, size=ts,
                             color=tuple(spec["text_color"]) if spec.get("text_color") else fc,
                             align="center", delay=end, font=font_override))
    return strokes, texts


def _resample_line(pts, step=8.0):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        out += _seg_points(a, b, step)[1:]
    return out


def _build_checklist(spec, x, y, rng, theme, width, amp, fc, font_override):
    """Tờ danh sách việc: khung + N dòng (ô vuông + gạch), có thể đánh dấu tick."""
    w = float(spec.get("w", 420))
    h = float(spec.get("h", 520))
    rows = int(spec.get("rows", 5))
    path = _closed(round_rect_path(x, y, w, h, float(spec.get("r", 8))), rng, amp)
    strokes = [Stroke(path, width=width, color=fc)]
    texts = []
    top = y + 30
    t = _chain(strokes)
    if spec.get("text"):
        ts = int(spec.get("text_size", 40))
        texts.append(TextRun(spec["text"], x + 30, top, size=ts, color=fc,
                             delay=t, font=font_override))
        t += max(len(spec["text"]) * CHAR_SPEED * 0.6, MIN_TEXT)
        top += ts * 1.5
    rh = (y + h - 24 - top) / float(max(rows, 1))
    s = min(36.0, rh * 0.55)
    items = spec.get("items") or []
    row_strokes, boxes, item_texts = [], [], []
    for i in range(rows):
        cy = top + rh * (i + 0.5)
        sq = _closed(round_rect_path(x + 30, cy - s / 2, s, s, 4, step=6), rng, 0.4)
        sq_stroke = Stroke(sq, width=width * 0.8, color=fc, dur=0.12)
        row_strokes.append(sq_stroke)
        boxes.append((x + 30, cy - s / 2))
        if i < len(items):
            txt = str(items[i])
            item_texts.append((sq_stroke, TextRun(txt, x + 30 + s + 18, cy - s * 0.72,
                                                  size=int(s * 1.15), color=fc, per_char=True,
                                                  dur=max(len(txt) * CHAR_SPEED * 0.6, MIN_TEXT),
                                                  font=font_override)))
        else:
            row_strokes.append(Stroke(hand_line((x + 30 + s + 20, cy), (x + w - 34, cy), rng,
                                                amp=0.8, step=12),
                                      width=width * 0.85, color=theme["muted"], dur=0.12))
    t = _chain(row_strokes, start=t, gap=0.02)
    for sq_stroke, tr in item_texts:      # chữ của dòng hiện ngay sau ô vuông của dòng đó
        tr.delay = sq_stroke.delay + 0.12
        texts.append(tr)
    checks = []
    green = tuple(spec["check_color"]) if spec.get("check_color") else theme.get("green", fc)
    for i in range(min(int(spec.get("checked", 0)), rows)):
        bx, by = boxes[i]
        checks.append(Stroke([(bx + s * 0.15, by + s * 0.5), (bx + s * 0.42, by + s * 0.82),
                              (bx + s * 1.05, by - s * 0.15)], width=width * 1.1,
                             color=green, dur=0.14))
    _chain(checks, start=t, gap=0.03)
    return strokes + row_strokes + checks, texts


def _build_clock(spec, x, y, rng, theme, width, amp, fc, font_override):
    """Đồng hồ tròn: mặt tròn mượt (tô nền được) + 12 vạch (vạch 3-6-9-12 dài hơn) + kim giờ đậm,
    kim phút + chấm tâm + nhãn dưới. (x, y) là tâm."""
    r = float(spec.get("r", 90))
    strokes = [Stroke(near_circle(x, y, r, rng, amp=amp * 0.8, start=-90, sweep=364), width=width, color=fc)]
    ticks = []
    for i in range(12):
        a = math.radians(i * 30)
        ca, sa = math.cos(a), math.sin(a)
        r0 = r * (0.76 if i % 3 == 0 else 0.84)
        ticks.append(Stroke([(x + ca * r0, y + sa * r0), (x + ca * r * 0.9, y + sa * r * 0.9)],
                            width=width * (0.85 if i % 3 == 0 else 0.6), color=fc, dur=0.03))
    t = _chain(strokes, gap=0.03)
    t = _chain(ticks, start=t, gap=0.012)
    hh = math.radians(float(spec.get("hour_angle", -60)))
    mm = math.radians(float(spec.get("minute_angle", -90)))
    hands = [Stroke(hand_line((x, y), (x + math.cos(hh) * r * 0.5, y + math.sin(hh) * r * 0.5),
                              rng, amp=0.3, step=8), width=width * 1.4, color=fc),
             Stroke(hand_line((x, y), (x + math.cos(mm) * r * 0.74, y + math.sin(mm) * r * 0.74),
                              rng, amp=0.3, step=8),
                    width=width, color=tuple(spec["hand_color"]) if spec.get("hand_color") else fc),
             _dot((x, y), width * 2.6, fc)]
    end = _chain(hands, start=t, gap=0.03)
    strokes += ticks + hands
    texts = []
    if spec.get("text"):
        ts = int(spec.get("text_size", 44))
        texts.append(TextRun(spec["text"], x, y + r + 18, size=ts,
                             color=tuple(spec["text_color"]) if spec.get("text_color") else fc,
                             align="center", delay=end, font=font_override))
    return strokes, texts


# Loại vẽ bằng code đã có hình SVG đẹp hơn: dựng bằng SVG, giữ nguyên ý nghĩa x, y, w, h, text, fill.
# (type -> hàm chọn tên SVG theo spec, căn đáy hình trong khung?)
SVG_ROUTES = {
    "house": (lambda s: "school" if s.get("flag") else "house", True),
    "motorbike": (lambda s: "motorbike", True),
    "plane": (lambda s: "airplane", False),
    "stairs": (lambda s: "stairs-up", True),
    "heart": (lambda s: "broken-heart" if s.get("broken") else "heart", False),
    "pin": (lambda s: "location-pin", False),
}


def route_to_svg(spec):
    """Spec house/motorbike/plane/stairs/heart/pin -> spec svg cùng khung bao (hình co vừa khung w×h,
    căn giữa ngang; nhà/xe/cầu thang đứng trên đáy khung, còn lại căn giữa dọc)."""
    import assets_lib
    kind = spec["type"]
    pick, bottom = SVG_ROUTES[kind]
    name = pick(spec)
    vx, vy, vw, vh = assets_lib.svg_viewbox(assets_lib.svg_asset(name))
    x, y = float(spec.get("x", 0)), float(spec.get("y", 0))
    if kind == "heart":
        bw = float(spec.get("w", 140))
        bh = bw * 0.92
    elif kind == "pin":
        bw = float(spec.get("w", 70)) * 1.1
        bh = float(spec.get("w", 70)) * 1.5
    else:
        dw, dh = _DEFAULT_WH[kind]
        bw, bh = float(spec.get("w") or dw), float(spec.get("h") or dh)
    k = min(bw / vw, bh / vh)
    sw, sh = vw * k, vh * k
    out = {key: v for key, v in spec.items() if key not in ("h", "flag", "broken", "steps", "flag_color", "arrow")}
    out.update(type="svg", name=name, w=sw, x=x + (bw - sw) / 2.0, y=y + (bh - sh) * (1.0 if bottom else 0.5))
    if kind in ("heart", "pin") and out.get("color"):
        # màu của tim/ghim cũ là màu cả hình: giờ viền mực, màu dùng cho nhãn
        out.setdefault("text_color", out["color"])
        out.pop("color")
    return out


SELF_FILL = ("svg", "icon", "image", "doc", "calendar", "money")


def build_element(spec, theme, rng, default_font_size=34):
    """把一条图元定义编译成 Element（笔画已抖动完毕）。"""
    if spec.get("type") in ("logo", "screen"):   # logo / màn hình app = ảnh trong bộ thương hiệu (brands.py)
        import brands
        spec = brands.logo_to_image(spec) if spec["type"] == "logo" else brands.screen_to_image(spec)
    if spec.get("type") in SVG_ROUTES:
        spec = route_to_svg(spec)
    kind = spec.get("type", "box")
    cue = spec.get("cue")
    color = tuple(spec["color"]) if spec.get("color") else None
    strokes = []
    texts = []
    x = float(spec.get("x", 0))
    y = float(spec.get("y", 0))
    if spec.get("width"):
        width = float(spec["width"])
    elif kind == "image":
        width = 3.2                         # ảnh màu: raster_draw tự quyết độ dày nét
    else:
        width = base_width(kind, spec)
    amp = float(spec.get("jitter", 1.15))
    fs = int(spec.get("size", default_font_size))
    fc = color or theme["ink"]
    # 元素级字体覆盖：行楷写拉丁缩写不好认，术语密集的元素可指定 "font": "sans"
    font_override = resolve_font(spec.get("font"))

    if kind == "title":
        texts.append(TextRun(spec.get("text", ""), x, y, size=fs, color=fc,
                             align=spec.get("align", "left"),
                             per_char=spec.get("per_char", True),
                             delay=0.0, font=font_override))
        # 手绘下划线
        tw = spec.get("text_width")
        if tw is None:
            try:
                fp = font_override or pick_font()
                tw = ImageFont.truetype(fp, int(round(fs * FONT_SIZE_SCALE.get(fp, 1.0)))).getlength(
                    spec.get("text", ""))
            except (OSError, FileNotFoundError):
                tw = _estimate_width(spec.get("text", ""), fs)
            if spec.get("align") == "center":
                x -= tw / 2.0
        uy = y + fs * 1.22
        # nét bút dạ hơi cong lên ở cuối (vung tay), không phải đường kẻ thước
        pts = _curve_through((x, uy + fs * 0.01), (x + tw * 0.5, uy + fs * 0.03), (x + tw, uy - fs * 0.03),
                             n=max(8, int(abs(tw) / 14)))
        pts = hand_polyline(pts, rng, amp=amp * 0.6)
        # 下划线等标题写完约 60% 再落笔，像人写完标题顺手划一道
        head_dur = max(len(spec.get("text", "")) * CHAR_SPEED, MIN_TEXT)
        strokes.append(Stroke(pts, width=width * (spec.get("rule_scale", 1.3)),
                              color=color or theme["accent"],
                              delay=head_dur * 0.6,
                              dur=max(abs(tw) / (DRAW_SPEED * 0.75), MIN_STROKE)))
    elif kind == "text":
        texts.append(TextRun(spec.get("text", ""), x, y, size=fs, color=fc,
                             align=spec.get("align", "left"),
                             per_char=spec.get("per_char", True),
                             font=font_override))
    elif kind == "box":
        w = float(spec.get("w", 240))
        h = float(spec.get("h", 110))
        r = float(spec.get("r", 16))
        s, path = _labeled_box(x, y, w, h, r, rng, theme, width, amp)
        strokes += s
        label = spec.get("text", "")
        if label:
            lsize = int(spec.get("text_size") or fit_size(label, w * 0.84, h * 0.46, lo=30, hi=96))
            texts.append(TextRun(label, x + w / 2.0, y + h / 2.0 - lsize * 0.52,
                                 size=lsize, color=fc, align="center",
                                 per_char=spec.get("per_char", True),
                                 delay=max(path_len(path) / DRAW_SPEED, MIN_STROKE) + 0.06,
                                 font=font_override))
    elif kind in ("line", "arrow"):
        p0 = (x, y)
        p1 = (float(spec.get("x2", x + 100)), float(spec.get("y2", y)))
        L = math.dist(p0, p1) or 1.0
        bend = float(spec.get("bend", 0) or 0)      # độ cong (tỉ lệ chiều dài, + cong sang trái hướng đi)
        if bend and not spec.get("dash"):
            nx, ny = -(p1[1] - p0[1]) / L, (p1[0] - p0[0]) / L
            mid = ((p0[0] + p1[0]) / 2.0 + nx * bend * L, (p0[1] + p1[1]) / 2.0 + ny * bend * L)
            pts = hand_polyline(_curve_through(p0, mid, p1, n=max(8, int(L / 14))), rng, amp=amp * 0.6)
            ctrl = (2 * mid[0] - (p0[0] + p1[0]) / 2.0, 2 * mid[1] - (p0[1] + p1[1]) / 2.0)
            ang = math.atan2(p1[1] - ctrl[1], p1[0] - ctrl[0])
        else:
            pts = hand_line(p0, p1, rng, amp=amp, step=15)
            ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        if spec.get("dash"):        # 虚线：表示「距离 / 相似度」这类度量关系
            segs = dashed_path(pts, dash=float(spec.get("dash", 20)),
                               gap=float(spec.get("gap", 14)))
            for i, seg in enumerate(segs):
                strokes.append(Stroke(seg, width=width * 0.9, color=fc,
                                      delay=i * 0.02, dur=0.06))
        else:
            strokes.append(Stroke(pts, width=width, color=fc))
        line_dur = max(path_len(pts) / DRAW_SPEED, MIN_STROKE)
        if spec.get("label"):       # 线段中点标签（如「近」「远」）
            lsize = int(spec.get("text_size", 32))
            lc = tuple(spec["label_color"]) if spec.get("label_color") else fc
            texts.append(TextRun(spec["label"],
                                 (p0[0] + p1[0]) / 2.0 + float(spec.get("label_dx", 0)),
                                 (p0[1] + p1[1]) / 2.0 - lsize * 1.45,
                                 size=lsize, color=lc, align="center",
                                 per_char=spec.get("per_char", True),
                                 delay=line_dur * 0.75, font=font_override))
        if kind == "arrow":
            # đầu mũi tên to theo chiều dài thân, một nét liền ngạnh-mũi-ngạnh
            strokes.append(arrow_head(p1, ang, head_size(L, spec), width, fc, rng,
                                      delay=line_dur * 0.9, angle=float(spec.get("head_angle", 30))))
    elif kind == "group":
        w = float(spec.get("w", 400))
        h = float(spec.get("h", 300))
        r = float(spec.get("r", 18))
        path = round_rect_path(x, y, w, h, r)
        dash_segs = dashed_path(path, dash=float(spec.get("dash", 20)),
                                gap=float(spec.get("gap", 13)))
        per = 0.02
        for i, seg in enumerate(dash_segs):
            strokes.append(Stroke(hand_polyline(seg, rng, amp=amp * 0.6),
                                  width=width * 0.85,
                                  color=color or theme["muted"],
                                  delay=i * per, dur=0.055))
        label = spec.get("text", "")
        if label:
            texts.append(TextRun(label, x + 18, y - int(spec.get("text_size", 30)) * 1.18,
                                 size=int(spec.get("text_size", 30)),
                                 color=color or theme["muted"], align="left",
                                 delay=0.35, font=font_override))
    elif kind == "dot":
        # 一个手画圆点 + 可选标签。散点的原子单位。
        r = float(spec.get("r", 18))
        d = max(TAU * r / DRAW_SPEED, MIN_STROKE)
        strokes.append(Stroke(near_circle(x, y, r, rng, amp=amp),
                              width=width * 0.9, color=fc, dur=d))
        label = spec.get("text", "")
        if label:
            lsize = int(spec.get("text_size", 34))
            pos = spec.get("label_pos", "below")
            if pos == "above":
                lx, ly, al = x, y - r - lsize * 1.3, "center"
            elif pos == "right":
                lx, ly, al = x + r * 1.5, y - lsize * 0.52, "left"
            else:
                lx, ly, al = x, y + r + lsize * 0.32, "center"
            texts.append(TextRun(label, lx + float(spec.get("label_dx", 0)), ly,
                                 size=lsize, color=fc, align=al,
                                 per_char=spec.get("per_char", True),
                                 delay=d * 0.7, font=font_override))

    elif kind == "scatter":
        # 散点图 / 向量空间：一批点放在同一张坐标底板上。
        # 整张图算「一个」图元（内部点按 stagger 依次亮起），
        # 所以密度预算不会被点数拖爆。
        w = float(spec.get("w", 700))
        h = float(spec.get("h", 560))
        if spec.get("axes", True):
            ax = [(x, y), (x, y + h), (x + w, y + h)]      # 竖轴 + 横轴（原点在左下）
            strokes.append(Stroke(hand_polyline(ax, rng, amp=amp * 0.8),
                                  width=width * 0.75, color=theme["muted"],
                                  dur=float(spec.get("axes_dur", 0.42))))
        base = float(spec.get("axes_dur", 0.42) if spec.get("axes", True) else 0.0)
        stagger = float(spec.get("stagger", 0.09))
        pr = float(spec.get("point_r", 19))
        for i, p in enumerate(spec.get("points", [])):
            px = x + float(p.get("dx", 0.5)) * w
            py = y + float(p.get("dy", 0.5)) * h
            rr = float(p.get("r", pr))
            pc = tuple(p["color"]) if p.get("color") else fc
            d = max(TAU * rr / DRAW_SPEED, 0.13)
            delay = base + i * stagger
            strokes.append(Stroke(near_circle(px, py, rr, rng, amp=amp),
                                  width=width * 0.9, color=pc,
                                  delay=delay, dur=d))
            if p.get("text"):
                lsize = int(p.get("text_size", spec.get("point_text_size", 32)))
                off = float(p.get("text_dy", -(rr + lsize * 1.25)))
                texts.append(TextRun(p["text"], px + float(p.get("text_dx", 0)),
                                     py + off, size=lsize, color=pc, align="center",
                                     per_char=p.get("per_char", True),
                                     delay=delay + d * 0.6, font=font_override))
        for g in spec.get("groups", []):
            gx = x + float(g.get("dx", 0.5)) * w
            gy = y + float(g.get("dy", 0.5)) * h
            texts.append(TextRun(g.get("text", ""), gx, gy,
                                 size=int(g.get("size", 34)),
                                 color=tuple(g["color"]) if g.get("color") else theme["muted"],
                                 align=g.get("align", "center"),
                                 per_char=g.get("per_char", True),
                                 delay=float(g.get("delay", base + 0.55)),
                                 font=resolve_font(g.get("font")) or font_override))

    elif kind == "cylinder":
        # 数据库圆柱：顶面椭圆 + 侧面（左壁 + 底弧 + 右壁），一笔连画。
        w = float(spec.get("w", 280))
        h = float(spec.get("h", 300))
        ry = w * float(spec.get("cap", 0.17))
        cx = x + w / 2.0
        top = ellipse_path(cx, y + ry, w / 2.0, ry, 0, 360, n=22, rng=rng, amp=amp * 0.5)
        strokes.append(Stroke(top, width=width, color=fc,
                              dur=max(math.pi * (w / 2.0 + ry) / DRAW_SPEED, MIN_STROKE)))
        side = _seg_points((x, y + ry), (x, y + h - ry), 14)
        side += ellipse_path(cx, y + h - ry, w / 2.0, ry, 180, 0, n=12,
                             rng=rng, amp=amp * 0.4)[1:]
        side += _seg_points((x + w, y + h - ry), (x + w, y + ry), 14)[1:]
        strokes.append(Stroke(hand_polyline(side, rng, amp=amp * 0.5),
                              width=width, color=fc, delay=0.16))
        label = spec.get("text", "")
        if label:
            lsize = int(spec.get("text_size", 38))
            texts.append(TextRun(label, cx, y + h * float(spec.get("label_dy", 0.55)),
                                 size=lsize, color=fc, align="center",
                                 per_char=spec.get("per_char", True),
                                 delay=0.55, font=font_override))

    elif kind == "bars":
        # 一排竖条：表示「一串数字」——向量的分量。
        vals = [float(v) for v in spec.get("values", [])]
        w = float(spec.get("w", 600))
        h = float(spec.get("h", 200))
        n = len(vals)
        base_y = y + h
        stagger = float(spec.get("stagger", 0.12))
        if spec.get("axis", True):
            strokes.append(Stroke(hand_line((x, base_y), (x + w, base_y), rng,
                                            amp=amp * 0.7, step=14),
                                  width=width * 0.7, color=theme["muted"],
                                  dur=max(w / (DRAW_SPEED * 2.4), MIN_STROKE)))
        if n:
            vmax = max(abs(v) for v in vals) or 1.0
            gapx = w / float(n)
            bw = gapx * float(spec.get("bar_ratio", 0.46))
            for i, v in enumerate(vals):
                bh = max(h * (abs(v) / vmax) * float(spec.get("height_ratio", 0.86)), 6.0)
                bx = x + i * gapx + (gapx - bw) / 2.0
                pts = [(bx, base_y)]
                pts += _seg_points((bx, base_y), (bx, base_y - bh), 11)[1:]
                pts += _seg_points((bx, base_y - bh), (bx + bw, base_y - bh), 11)[1:]
                pts += _seg_points((bx + bw, base_y - bh), (bx + bw, base_y), 11)[1:]
                strokes.append(Stroke(hand_polyline(pts, rng, amp=amp * 0.55),
                                      width=width * 0.9, color=fc,
                                      delay=0.14 + i * stagger,
                                      dur=max((2 * bh + bw) / DRAW_SPEED, 0.14)))
        if spec.get("text"):
            lsize = int(spec.get("text_size", 34))
            texts.append(TextRun(spec["text"], x + w / 2.0, base_y + lsize * 0.42,
                                 size=lsize, color=color or theme["muted"],
                                 align="center", per_char=spec.get("per_char", True),
                                 delay=0.14 + n * stagger + 0.12, font=font_override))

    elif kind == "stick":
        strokes, texts = _build_stick(spec, x, y, rng, theme, width, amp, fc, font_override)
    elif kind == "scene":
        from stickman_style import scene_items
        from assets_lib import svg_asset, svg_viewbox
        names=scene_items(spec["name"])
        scene_w=float(spec.get("w",840))
        scene_h=float(spec.get("h",260))
        for i,name in enumerate(names):
            vx,vy,vw,vh=svg_viewbox(svg_asset(name))
            sw=min(scene_w*.27,scene_h*vw/vh)
            child=build_element({"type":"svg","name":name,"x":x+i*scene_w/3+(scene_w/3-sw)/2,
                                 "y":y+scene_h-sw*vh/vw,"w":sw,"color":spec.get("color") or [150,146,139],
                                 "width":max(2,width*.65)},theme,rng)
            strokes.extend(child.strokes)
        _chain(strokes,gap=.01)
    elif kind == "checklist":
        strokes, texts = _build_checklist(spec, x, y, rng, theme, width, amp, fc, font_override)
    elif kind == "clock":
        strokes, texts = _build_clock(spec, x, y, rng, theme, width, amp, fc, font_override)

    else:
        from assets_lib import BUILDERS     # import muộn: assets_lib cũng import từ sketch
        if kind not in BUILDERS:
            raise ValueError("未知图元类型: %s" % kind)
        strokes, texts = BUILDERS[kind](spec, x, y, rng, theme, width, amp, fc, font_override)

    # "fill" của spec: tô nét đầu tiên (khung) khi nó khép lại. svg / icon / ảnh và các loại tự xử lý fill
    # (doc, calendar, money) bỏ qua bước này.
    fill = spec.get("fill")
    if fill and strokes and kind not in SELF_FILL and strokes[0].fill is None and strokes[0].width > 0:
        strokes[0].fill = tuple(fill) if isinstance(fill, (list, tuple)) else theme.get("box_fill")

    # 整体绘制速度缩放：复合作图（散点/圆柱）笔画多，可整体调快，
    # 让「画完这张图」的耗时与这一句话的时长对得上。
    sc = float(spec.get("dur_scale", 1.0))
    if sc != 1.0:
        for st in strokes:
            st.dur = stroke_dur(st) * sc
            st.delay *= sc
        for tr in texts:
            tr.dur = text_dur(tr) * sc
            tr.delay *= sc

    if spec.get("delay"):
        for st in strokes:
            st.delay += float(spec["delay"])
        for tr in texts:
            tr.delay += float(spec["delay"])

    return Element(kind, strokes, texts, cue=cue, spec=spec)


def path_len(pts):
    total = 0.0
    for i in range(1, len(pts)):
        total += math.dist(pts[i - 1], pts[i])
    return total


def _estimate_width(text, size):
    """CJK 粗略宽度估算（字形宽度 ≈ 0.98 * size，ASCII ≈ 0.55）。"""
    w = 0.0
    for ch in text:
        w += size * (0.55 if ord(ch) < 0x2E80 else 0.98)
    return w


# ----------------------------------------------------------------- 绘制
def partial_points(pts, cum, t):
    """取笔画前 t 比例的点列（t<=0 返回空，t>=1 返回全量）。"""
    if t <= 0.0 or len(pts) < 2:
        return []
    if t >= 1.0:
        return pts
    total = cum[-1]
    if total <= 0:
        return pts
    target = total * t
    out = [pts[0]]
    for i in range(1, len(pts)):
        if cum[i] <= target:
            out.append(pts[i])
        else:
            seg = cum[i] - cum[i - 1]
            f = (target - cum[i - 1]) / seg if seg > 1e-9 else 0.0
            out.append((pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f,
                        pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f))
            break
    return out


def _ease(x):
    """Tay người vẽ: chậm lúc đặt bút và lúc nhấc bút, nhanh ở giữa nét.
    Trộn 40% tuyến tính để nét ngắn không bị ì ở đầu."""
    return 0.4 * x + 0.6 * (0.5 - 0.5 * math.cos(math.pi * x))


def element_progress(el, t):
    """把元素整体进度 t 展开成每条笔画/文字的局部进度。"""
    if t >= 1.0:
        # xong hẳn: mọi nét/chữ = 1. Tính (now - delay)/d có thể ra 0.9999999 do sai số dấu phẩy động,
        # khiến chữ kết thúc phần tử bị kẹt ở trạng thái "đang viết" (vài ký tự cuối mờ) suốt phần còn lại.
        return [1.0] * len(el.strokes), [1.0] * len(el.texts)
    dur = el.duration()
    now = t * dur
    out_s, out_t = [], []
    for st in el.strokes:
        d = stroke_dur(st)
        local = max(0.0, min(1.0, (now - st.delay) / d if d > 0 else 1.0))
        out_s.append(_ease(local))
    for tr in el.texts:
        d = text_dur(tr)
        local = (now - tr.delay) / d if d > 0 else 1.0
        out_t.append(max(0.0, min(1.0, local)))
    return out_s, out_t


def _scale_pts(pts, s):
    return [(p[0] * s, p[1] * s) for p in pts]


def draw_element(draw, el, t, fonts, scale, theme, rng_chars=None):
    """把一个元素画到 draw 上，t 为该元素整体进度（0..1）。"""
    """Trả về vị trí đầu bút (toạ độ logic) nếu phần tử đang được vẽ dở, ngược lại None."""
    if t <= 0.0:
        return None
    if el.kind == "image":      # ảnh màu: raster_draw tự vẽ (lên nét -> tô màu), trả ngòi bút
        import raster_draw
        return raster_draw.draw_image(draw, el, t, scale, theme)
    prog_s, prog_t = element_progress(el, t)
    tip = None
    now = t * el.duration()
    bg = theme["bg"]

    # Vẽ theo thứ tự hoạ sĩ: mỗi nét tô nền (nếu có, khi nét đã khép) rồi mới vẽ viền của nó, nên hình
    # vẽ sau có nền che được nét của hình vẽ trước (nắp che thân, vật phía trước che vật phía sau).
    # Nền hiện dần trong FILL_FADE giây sau khi nét viền xong, không bật ra đủ màu trong một khung.
    for st, lp in zip(el.strokes, prog_s):
        if lp <= 0:
            continue
        if st.fill and lp >= 1.0 and len(st.pts) > 2:
            a = max(0.0, min(1.0, (now - st.delay - stroke_dur(st)) / FILL_FADE)) if t < 1.0 else 1.0
            if a > 0:
                col = tuple(int(round(b + (f - b) * a)) for f, b in zip(st.fill, bg))
                draw.polygon(_scale_pts(st.fill_pts or st.pts, scale), fill=col)
        if st.width <= 0:           # nét chỉ để tô nền (không có viền)
            continue
        pts = partial_points(st.pts, st.cum, lp)
        if len(pts) < 2:
            continue
        # sai số dấu phẩy động: nét đã xong vẫn có thể ra 0.99999.
        # Nét quá ngắn (chấm mắt, chi tiết li ti) không kéo bút theo: bút nhảy liên tục
        # giữa các chi tiết nhỏ trông giật; để bút đứng yên, nét nhỏ tự hiện ra.
        if lp < 0.999 and st.length >= TIP_MIN_STROKE:
            tip = pts[-1]
        sp = _scale_pts(pts, scale)
        wpx = max(1, int(round(st.width * scale)))
        draw.line(sp, fill=st.color or theme["ink"], width=wpx, joint="curve")
        r = wpx / 2.0
        for p in (sp[0], sp[-1]):
            draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r],
                         fill=st.color or theme["ink"])

    for tr, lp in zip(el.texts, prog_t):
        if lp <= 0:
            continue
        p = _draw_text_run(draw, tr, lp, fonts, scale, theme, rng_chars)
        if lp < 0.999 and p is not None:
            tip = p
    return tip


def draw_pencil(draw, tip, scale, angle=-55.0, length=150.0, width=22.0):
    """Bút chì vàng, đầu nhọn chạm vào điểm đang vẽ, thân chéo lên bên phải."""
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)          # hướng từ ngòi lên thân
    nx, ny = -uy, ux
    hw = width / 2.0

    def P(d, o):
        return ((tip[0] + ux * d + nx * o) * scale, (tip[1] + uy * d + ny * o) * scale)

    outline = (60, 52, 40)
    cone = 30.0
    draw.polygon([P(0, 0), P(cone, -hw), P(cone, hw)], fill=(236, 205, 160), outline=outline)
    draw.polygon([P(0, 0), P(cone * 0.35, -hw * 0.35), P(cone * 0.35, hw * 0.35)], fill=(55, 55, 58))
    body_end = length - 26
    draw.polygon([P(cone, -hw), P(body_end, -hw), P(body_end, hw), P(cone, hw)],
                 fill=(245, 196, 48), outline=outline)
    draw.line([P(cone, 0), P(body_end, 0)], fill=(222, 170, 30), width=max(1, int(2 * scale)))
    draw.polygon([P(body_end, -hw), P(body_end + 10, -hw), P(body_end + 10, hw), P(body_end, hw)],
                 fill=(180, 180, 186), outline=outline)
    draw.polygon([P(body_end + 10, -hw), P(length, -hw), P(length, hw), P(body_end + 10, hw)],
                 fill=(236, 140, 150), outline=outline)


_TEXT_LAYERS = {}
_RAMPS = {}


def _text_layer(tr, font, scale):
    """Mặt nạ chữ (ảnh L) của cả dòng, dựng một lần rồi dùng lại mọi khung.
    Mỗi ký tự có độ rung tay cố định theo hạt giống của dòng, nên chữ không rung giữa các khung."""
    key = (id(tr), tr.text, scale)
    if key not in _TEXT_LAYERS:
        chars = list(tr.text)
        widths = [font.getlength(c) for c in chars]
        total_w = sum(widths)
        pad = int(tr.size * scale * 0.4) + 4
        bottom = font.getbbox(tr.text)[3]
        layer = Image.new("L", (int(total_w) + pad * 2, int(bottom) + pad * 2), 0)
        d = ImageDraw.Draw(layer)
        rng = random.Random("%s|%d|%d" % (tr.text, round(tr.x), round(tr.y)))
        x = 0.0
        for c, cw in zip(chars, widths):
            jx = rng.uniform(-0.45, 0.45) * scale if tr.wobble else 0.0
            jy = rng.uniform(-0.55, 0.55) * scale if tr.wobble else 0.0
            d.text((pad + x + jx, pad + jy), c, font=font, fill=255)
            x += cw
        _TEXT_LAYERS[key] = (layer, pad, total_w)
    return _TEXT_LAYERS[key]


def _ramp(w, h):
    """Dải chuyển 255 -> 0 từ trái sang phải: mép mờ của phần chữ đang lộ ra."""
    key = (w, h)
    if key not in _RAMPS:
        g = Image.linear_gradient("L").rotate(90, expand=True)   # trái 255 -> phải 0
        _RAMPS[key] = g.resize((w, h))
    return _RAMPS[key]


def _draw_text_run(draw, tr, lp, fonts, scale, theme, rng):
    """Viết một dòng chữ. Trả về vị trí đầu bút (toạ độ logic) khi đang viết dở.

    Chữ lộ dần theo chiều ngang với mép mờ thay vì bật ra từng ký tự: chữ nhỏ viết
    từng ký tự trông giật, lộ theo hàng ngang thì mượt và bút chì trượt đều theo dòng."""
    font = fonts.get(tr.size, scale, tr.font)
    color = tr.color or theme["ink"]
    if not tr.per_char:
        # cả dòng hiện mờ dần trong 60% đầu thời lượng
        a = max(0.0, min(1.0, (lp - 0.1) / 0.6))
        if a <= 0:
            return None
        x = tr.x
        if tr.align == "center":
            x = tr.x - font.getlength(tr.text) / (2.0 * scale)
        col = tuple(int(b + (f - b) * a) for f, b in zip(color, theme["bg"]))
        draw.text((x * scale, tr.y * scale), tr.text, font=font, fill=col)
        return None

    layer, pad, total_w = _text_layer(tr, font, scale)
    x0 = tr.x * scale
    if tr.align == "center":
        x0 -= total_w / 2.0
    ox, oy = int(round(x0)) - pad, int(round(tr.y * scale)) - pad
    if lp >= 1.0:
        draw.bitmap((ox, oy), layer, fill=color)
        return None
    feather = max(4, int(tr.size * scale * 0.7))
    reveal = pad + total_w * lp                     # mép phải phần đã lộ, trong toạ độ lớp chữ
    mask = Image.new("L", layer.size, 0)
    solid = int(reveal - feather)
    if solid > 0:
        mask.paste(255, (0, 0, solid, layer.size[1]))
    mask.paste(_ramp(feather, layer.size[1]), (solid, 0))
    draw.bitmap((ox, oy), ImageChops.multiply(layer, mask), fill=color)
    # bút đi ngang theo dòng, nhấp nhô nhẹ như đang viết
    tx = (ox + reveal - feather * 0.35) / scale
    ty = tr.y + tr.size * (0.72 + 0.07 * math.sin(lp * 40.0))
    return (tx, ty)


def draw_static(img, draw, elements, progress, fonts, scale, theme, seed=7):
    """按 progress 字典（元素索引 -> t）绘制全部元素到 draw。"""
    rng = random.Random(seed)
    for i, el in enumerate(elements):
        t = progress.get(i, 1.0)
        draw_element(draw, el, t, fonts, scale, theme, rng)


# ----------------------------------------------------------------- 自测入口
def main():
    import argparse
    import json

    from PIL import Image, ImageDraw

    ap = argparse.ArgumentParser(description="把一个 shot JSON 渲染成静态 PNG（t=1）")
    ap.add_argument("shot", help="shot JSON 路径")
    ap.add_argument("--out", default="sketch_preview.png")
    ap.add_argument("--t", type=float, default=1.0, help="整体进度 0..1")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--font", default=None)
    a = ap.parse_args()

    with open(a.shot, encoding="utf-8") as f:
        spec = json.load(f)

    theme = THEMES[spec.get("theme", "ink")]
    size = tuple(spec.get("size", [1080, 1920]))
    scale = a.scale
    fonts = Fonts(pick_font(a.font))
    rng = random.Random(spec.get("seed", 11))

    elements = [build_element(e, theme, rng) for e in spec.get("elements", [])]

    img = Image.new("RGB", (int(size[0] * scale), int(size[1] * scale)), theme["bg"])
    draw = ImageDraw.Draw(img)
    for i, el in enumerate(elements):
        draw_element(draw, el, a.t, fonts, scale, theme, random.Random(100 + i))
    img.save(a.out)
    print("OK ->", a.out)


if __name__ == "__main__":
    main()
