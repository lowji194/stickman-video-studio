# -*- coding: utf-8 -*-
"""
Vẽ ảnh màu (PNG/JPG) theo kiểu "dòng nét" (stroke-stream)
=========================================================
Phần tử {"type": "image", "path": ..., "x", "y", "w", "h", "ink": "grid"|"skeleton", "cue": ...}
vẽ một ảnh người dùng tải lên (logo, ảnh sản phẩm, minh hoạ AI) như có người cầm bút vẽ:

  1) Lên nét (ink, 2/3 thời lượng): ngòi bút chạy theo đường đi liền mạch qua các nét đậm
     của ảnh, nét mực hiện ra ngay sau ngòi bút.
       - "grid"     : chia ảnh thành lưới ô, gom các ô có mực thành dòng nét (chủ thể -> chữ ->
                      đường viền), đi theo mật độ mực (mặc định, ổn định với mọi loại ảnh).
       - "skeleton" : làm mảnh nét về xương 1px (Zhang-Suen) rồi lần theo từng nét — bám sát hơn
                      với tranh nét rõ (minh hoạ, logo).
  2) Tô màu (color, 1/3): màu gốc lộ dần từ trên xuống theo một mép sóng, bị "kẹt" lại một
     chút ở các đường viền (contour-wipe), ngòi bút quét qua lại theo mép đang lộ.

Nền ảnh gần trắng (hoặc trùng màu bốn góc ảnh, hoặc trong suốt) được coi là giấy: không đè
lên nền giấy của cảnh.

Tất cả phần tốn kém (ngưỡng thích nghi, đường đi của bút, bản đồ thời điểm lộ của từng điểm
ảnh) tính MỘT lần cho mỗi phần tử rồi lưu đệm; mỗi khung chỉ còn vài phép ngưỡng + dán của
Pillow trên vùng ảnh, nên khung hình 1080x1920@60fps, scale 2.0 vẫn rẻ. Không cần OpenCV.

Thuật toán chuyển (port) và rút gọn từ scripts/stream_render.py và
scripts/render_stream_whiteboard.py của dự án srt-whiteboard-animation
(https://github.com/geeklee/srt-whiteboard-animation, giấy phép MIT, © geeklee).
Khác bản gốc: thay vì vẽ cộng dồn từng khung lên canvas (cần trạng thái), ở đây mỗi điểm
ảnh được gán sẵn "thời điểm lộ" — khung bất kỳ dựng lại được chỉ từ tiến độ t, đúng với
cách engine dựng lại cả khung hình mỗi lần (xem trước một khung, tua, render song song).
"""
import collections
import math
import os

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps

from sketch import Stroke

INK_FRAC = 2.0 / 3.0       # tỉ lệ thời lượng lên nét : tô màu = 2 : 1 (như bản gốc)
DEFAULT_DUR = 3.2          # giây, thời lượng tự nhiên của phần tử ảnh
WORK_MAX = 900             # cạnh dài tối đa (px logic) khi phân tích ảnh
ADAPT_SIGMA = 2.6          # ≈ adaptiveThreshold Gaussian 15x15 của bản gốc
ADAPT_C = 10               # điểm tối hơn trung bình lân cận quá C mức xám -> mực
PAPER_WHITE = 228          # min(R,G,B) từ đây trở lên bắt đầu coi là giấy
BG_MATCH = 28              # sai khác (tổng 3 kênh) với màu bốn góc ảnh -> giấy
WIPE_DECAY = 0.86
WIPE_DELAY_RATIO = 0.04
COLOR_SWEEPS = 4           # số lượt ngòi bút quét ngang khi tô màu
CACHE_MAX = 6

_CACHE = collections.OrderedDict()


# ----------------------------------------------------------------- phần tử
def resolve_path(spec):
    """Đường dẫn ảnh: tuyệt đối, hoặc tương đối theo spec["base_dir"] / biến môi trường
    VIDEO_PROJECT_DIR / thư mục hiện tại."""
    p = str(spec.get("path") or "").strip()
    if not p:
        raise ValueError("Phần tử ảnh thiếu \"path\"")
    if os.path.isabs(p):
        cands = [p]
    else:
        cands = [os.path.join(b, p) for b in (spec.get("base_dir"), os.environ.get("VIDEO_PROJECT_DIR"))
                 if b] + [os.path.abspath(p)]
    for c in cands:
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise ValueError("Không tìm thấy ảnh: %s" % p)


def build_image(spec, x, y, rng, theme, width, amp, fc, font):
    """Builder kiểu assets_lib: một "nét" vô hình phủ khung ảnh, chỉ để mang thời lượng
    (và khung bao cho bước kiểm tra bố cục). Việc vẽ thật nằm ở draw_image()."""
    resolve_path(spec)                                     # báo lỗi sớm nếu thiếu file
    w = float(spec.get("w", 480))
    h = float(spec.get("h", 480))
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    return [Stroke(pts, dur=float(spec.get("dur", DEFAULT_DUR)))], []


# ----------------------------------------------------------------- tiện ích ảnh
def _gauss(arr, sigma):
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(sigma)), dtype=np.float32)


def _load_rgba(path):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    return im.convert("RGBA")


def _paperness(rgb, alpha):
    """0..1: mức "là giấy" của từng điểm (gần trắng, trùng màu nền bốn góc, hoặc trong suốt)."""
    h, w = rgb.shape[:2]
    m = max(2, min(h, w) // 50)
    corners = np.concatenate([rgb[:m, :m].reshape(-1, 3), rgb[:m, -m:].reshape(-1, 3),
                              rgb[-m:, :m].reshape(-1, 3), rgb[-m:, -m:].reshape(-1, 3)])
    corner_a = np.concatenate([alpha[:m, :m].ravel(), alpha[:m, -m:].ravel(),
                               alpha[-m:, :m].ravel(), alpha[-m:, -m:].ravel()])
    white = np.clip((rgb.min(axis=2) - PAPER_WHITE) / (250.0 - PAPER_WHITE), 0.0, 1.0)
    paper = white
    if (corner_a > 200).mean() > 0.8:
        bg = np.median(corners[corner_a > 200], axis=0)
        spread = np.abs(corners[corner_a > 200] - bg).sum(axis=1)
        # bốn góc là một màu nền phẳng VÀ sáng (giấy kem / xám nhạt): coi như giấy.
        # Nền đậm (logo trên nền đỏ…) thì giữ nguyên, nếu không cả ảnh sẽ biến mất.
        if np.median(spread) < BG_MATCH * 0.5 and bg.min() >= 200:
            diff = np.abs(rgb - bg).sum(axis=2)
            paper = np.maximum(paper, np.clip((BG_MATCH * 1.4 - diff) / (BG_MATCH * 0.8), 0.0, 1.0))
    a = alpha / 255.0
    return 1.0 - (1.0 - paper) * a                         # trong suốt -> giấy


# ----------------------------------------------------------------- dòng nét theo lưới (port)
def _components(active):
    """Gán nhãn 8-liên thông cho các ô có mực (BFS, thay cv2.connectedComponents)."""
    rows, cols = active.shape
    seen = np.zeros_like(active, dtype=bool)
    comps = []
    for r0, c0 in zip(*np.nonzero(active)):
        if seen[r0, c0]:
            continue
        stack, cells = [(r0, c0)], []
        seen[r0, c0] = True
        while stack:
            r, c = stack.pop()
            cells.append((int(r), int(c)))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < rows and 0 <= cc < cols and active[rr, cc] and not seen[rr, cc]:
                        seen[rr, cc] = True
                        stack.append((rr, cc))
        comps.append(cells)
    return comps


def _bounds(cells):
    rs = [r for r, _ in cells]
    cs = [c for _, c in cells]
    return min(rs), min(cs), max(rs), max(cs)


def _split_bridge(cells, min_side=20):
    """Tách một mảng rất rộng chỉ nối nhau bằng một "cầu" mảnh (đường nền, mũi tên…)."""
    if len(cells) < min_side * 2:
        return [cells]
    r0, c0, r1, c1 = _bounds(cells)
    height, width = r1 - r0 + 1, c1 - c0 + 1
    if width < 16 or height < 10:
        return [cells]
    counts = collections.Counter(c for _, c in cells)
    limit = max(3, int(math.ceil(height * 0.30)))
    guard, valleys, start = 4, [], None
    for col in range(c0, c1 + 2):
        low = col <= c1 and counts.get(col, 0) <= limit
        if low and start is None:
            start = col
        elif not low and start is not None:
            end = col - 1
            if end - start + 1 >= 2 and start > c0 + guard and end < c1 - guard:
                valleys.append((start, end))
            start = None
    if not valleys:
        return [cells]
    s, e = max(valleys, key=lambda b: (b[1] - b[0], -b[0]))
    cut = (s + e) // 2
    left = [x for x in cells if x[1] <= cut]
    right = [x for x in cells if x[1] > cut]
    if len(left) < min_side or len(right) < min_side:
        return [cells]
    return _split_bridge(left, min_side) + _split_bridge(right, min_side)


def _merge_small(comps, threshold):
    big = [c for c in comps if len(c) > threshold]
    small = [c for c in comps if len(c) <= threshold]
    if not small or not big:
        return comps
    cent = np.array([np.mean(c, axis=0) for c in big])
    merged = [list(c) for c in big]
    for cells in small:
        m = np.mean(cells, axis=0)
        merged[int(((cent - m) ** 2).sum(axis=1).argmin())].extend(cells)
    return merged


def _classify(active):
    """Chia mảng mực thành chủ thể (lớn nhất) -> chữ (dẹt, đặc) -> đường viền lẻ."""
    comps = [c for c in _components(active) if c]
    if not comps:
        return []
    comps = [p for c in comps for p in _split_bridge(c)]
    total = sum(len(c) for c in comps)
    comps = _merge_small(comps, max(3, int(total * 0.005)))
    subject = max(range(len(comps)), key=lambda k: len(comps[k]))
    groups = []
    for k, cells in enumerate(comps):
        r0, c0, r1, c1 = _bounds(cells)
        hh, ww = r1 - r0 + 1, c1 - c0 + 1
        dens = len(cells) / float(hh * ww)
        if k == subject:
            kind, rank = "subject", 0
        elif hh >= 2 and ww / float(hh) >= 2.2 and dens >= 0.5:
            kind, rank = "text", 1
        else:
            kind, rank = "contour", 2
        groups.append((kind, cells, (rank, r0, c0)))
    groups.sort(key=lambda g: g[2])
    return [(k, c) for k, c, _ in groups]


def _boxes_touch(a, b, margin=2):
    return not (a[3] + margin < b[1] or b[3] + margin < a[1] or a[2] + margin < b[0] or b[2] + margin < a[0])


def _group_regions(groups):
    """Giữ các phần chạm nhau (khung nhãn + chữ + mũi tên) trong cùng một vùng vẽ."""
    regions, boxes = [], []
    for g in groups:
        gb = _bounds(g[1])
        touching = [k for k, b in enumerate(boxes) if _boxes_touch(gb, b)]
        if not touching:
            regions.append([g])
            boxes.append(gb)
            continue
        t = touching[0]
        regions[t].append(g)
        b = boxes[t]
        boxes[t] = (min(b[0], gb[0]), min(b[1], gb[1]), max(b[2], gb[2]), max(b[3], gb[3]))
        for k in reversed(touching[1:]):
            regions[t].extend(regions.pop(k))
            o = boxes.pop(k)
            b = boxes[t]
            boxes[t] = (min(b[0], o[0]), min(b[1], o[1]), max(b[2], o[2]), max(b[3], o[3]))
    return regions


def _density_seed(cells, cell_set):
    best, score = cells[0], -1
    for r, c in cells:
        s = sum(1 for dr in range(-2, 3) for dc in range(-2, 3) if (r + dr, c + dc) in cell_set)
        if s > score:
            best, score = (r, c), s
    return best


def _gradient_walk(cells):
    """Đi tham lam theo mật độ mực: ưu tiên ô lân cận còn nhiều mực, ít đổi hướng; hết đường
    thì nhảy sang ô chưa vẽ gần nhất."""
    if not cells:
        return []
    cell_set = set(cells)
    arr = np.array(cells)
    index = {c: k for k, c in enumerate(cells)}
    left = np.ones(len(cells), dtype=bool)
    cur = _density_seed(cells, cell_set)
    left[index[cur]] = False
    visited = {cur}
    path, prev = [cur], (0, 0)
    while len(path) < len(cells):
        nb = [(cur[0] + dr, cur[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
              if (dr or dc) and (cur[0] + dr, cur[1] + dc) in cell_set
              and (cur[0] + dr, cur[1] + dc) not in visited]
        if nb:
            def cost(cell):
                local = sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                            if (cell[0] + dr, cell[1] + dc) in cell_set
                            and (cell[0] + dr, cell[1] + dc) not in visited)
                step = (cell[0] - cur[0], cell[1] - cur[1])
                return (-local, (step[0] - prev[0]) ** 2 + (step[1] - prev[1]) ** 2, cell)
            nxt = min(nb, key=cost)
        else:
            idx = np.nonzero(left)[0]
            d = ((arr[idx] - cur) ** 2).sum(axis=1)
            nxt = tuple(int(v) for v in arr[idx[int(d.argmin())]])
        prev = (nxt[0] - cur[0], nxt[1] - cur[1])
        path.append(nxt)
        visited.add(nxt)
        left[index[nxt]] = False
        cur = nxt
    return path


def _nearest_order(cells, seed):
    arr = np.array(cells)
    left = np.ones(len(cells), dtype=bool)
    k = cells.index(seed) if seed in cells else 0
    out = []
    while True:
        left[k] = False
        out.append(cells[k])
        idx = np.nonzero(left)[0]
        if not len(idx):
            return out
        k = int(idx[((arr[idx] - arr[k]) ** 2).sum(axis=1).argmin()])


def _text_scan(cells, seg=4):
    """Vùng chữ: quét ngang từng dải seg cột, trong dải đi theo ô gần nhất (như viết chữ)."""
    left0 = min(c for _, c in cells)
    buckets = collections.defaultdict(list)
    for cell in cells:
        buckets[(cell[1] - left0) // seg].append(cell)
    out, tail = [], None
    for key in sorted(buckets):
        sc = buckets[key]
        seed = (min(sc, key=lambda c: (c[0] - tail[0]) ** 2 + (c[1] - tail[1]) ** 2)
                if tail else min(sc))
        o = _nearest_order(sc, seed)
        out.extend(o)
        tail = o[-1]
    return out


def _chain(paths):
    """Nối các đường: lần lượt chọn đường có đầu (hoặc cuối — thì đảo chiều) gần đuôi nhất."""
    remaining = [p for p in paths if p]
    out, tail = [], None
    while remaining:
        if tail is None:
            k = 0
        else:
            k = min(range(len(remaining)), key=lambda i: min(
                (remaining[i][0][0] - tail[0]) ** 2 + (remaining[i][0][1] - tail[1]) ** 2,
                (remaining[i][-1][0] - tail[0]) ** 2 + (remaining[i][-1][1] - tail[1]) ** 2))
        p = remaining.pop(k)
        if tail is not None and len(p) > 1:
            dh = (p[0][0] - tail[0]) ** 2 + (p[0][1] - tail[1]) ** 2
            de = (p[-1][0] - tail[0]) ** 2 + (p[-1][1] - tail[1]) ** 2
            if de < dh:
                p = p[::-1]
        out.append(p)
        tail = p[-1]
    return out


def grid_path(active):
    """Thứ tự vẽ các ô có mực: chủ thể -> chữ -> viền, mỗi vùng vẽ xong mới sang vùng khác."""
    if not active.any():
        return []
    regions = _group_regions(_classify(active))
    streams = []
    for region in regions:
        paths = [(_text_scan(c) if k == "text" else _gradient_walk(c)) for k, c in region]
        streams.append([cell for p in _chain(paths) for cell in p])
    return [cell for s in _chain(streams) for cell in s]


# ----------------------------------------------------------------- dòng nét theo xương (port)
def zhang_suen(mask, max_iter=160):
    img = np.pad(mask.astype(np.uint8), 1)
    for _ in range(max_iter):
        changed = False
        for step in (0, 1):
            p2, p3, p4 = img[:-2, 1:-1], img[:-2, 2:], img[1:-1, 2:]
            p5, p6, p7 = img[2:, 2:], img[2:, 1:-1], img[2:, :-2]
            p8, p9 = img[1:-1, :-2], img[:-2, :-2]
            center = img[1:-1, 1:-1]
            nbs = [p2, p3, p4, p5, p6, p7, p8, p9]
            trans = sum(((nbs[i] == 0) & (nbs[(i + 1) % 8] == 1)).astype(np.uint8) for i in range(8))
            count = sum(n.astype(np.uint8) for n in nbs)
            if step == 0:
                m = ((center == 1) & (count >= 2) & (count <= 6) & (trans == 1)
                     & ((p2 * p4 * p6) == 0) & ((p4 * p6 * p8) == 0))
            else:
                m = ((center == 1) & (count >= 2) & (count <= 6) & (trans == 1)
                     & ((p2 * p4 * p8) == 0) & ((p2 * p6 * p8) == 0))
            if m.any():
                center[m] = 0
                changed = True
        if not changed:
            break
    return img[1:-1, 1:-1].astype(bool)


_N8 = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]


def _skel_nb(skel, p):
    x, y = p
    h, w = skel.shape
    out = []
    for dx, dy in _N8:
        nx, ny = x + dx, y + dy
        if not (0 <= nx < w and 0 <= ny < h and skel[ny, nx]):
            continue
        if dx and dy and (skel[y, nx] or skel[ny, x]):
            continue                                       # đã có cầu vuông góc, bỏ đường chéo thừa
        out.append((nx, ny))
    return out


def trace_skeleton(skel, min_points=8):
    """Lần xương 1px thành các nét có thứ tự; ở chỗ giao đi theo nhánh thẳng nhất."""
    ys, xs = np.nonzero(skel)
    pts = list(zip(xs.tolist(), ys.tolist()))
    if not pts:
        return []
    nbs = {p: _skel_nb(skel, p) for p in pts}
    starts = [p for p in pts if len(nbs[p]) == 1] + [p for p in pts if len(nbs[p]) > 2] + pts
    used = set()
    strokes = []

    def key(a, b):
        return (a, b) if a <= b else (b, a)

    for s in starts:
        for nb in nbs[s]:
            if key(s, nb) in used:
                continue
            path, prev, cur = [s], s, nb
            used.add(key(s, nb))
            while True:
                path.append(cur)
                vx, vy = cur[0] - prev[0], cur[1] - prev[1]
                fresh = [p for p in nbs[cur] if key(cur, p) not in used and p != prev]
                if not fresh:
                    break
                vl = math.hypot(vx, vy) or 1.0
                nxt = max(fresh, key=lambda p: (vx * (p[0] - cur[0]) + vy * (p[1] - cur[1]))
                          / (vl * math.hypot(p[0] - cur[0], p[1] - cur[1])))
                used.add(key(cur, nxt))
                prev, cur = cur, nxt
            if len(path) >= min_points:
                strokes.append(path)
    return strokes


def _resample(pts, spacing):
    if len(pts) < 2:
        return list(pts)
    a = np.array(pts, dtype=np.float64)
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(a, axis=0).T))])
    if cum[-1] < spacing:
        return [tuple(a[0]), tuple(a[-1])]
    n = max(2, int(round(cum[-1] / spacing)))
    tt = np.linspace(0, cum[-1], n + 1)
    return list(zip(np.interp(tt, cum, a[:, 0]), np.interp(tt, cum, a[:, 1])))


def _chaikin(pts):
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        out.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
        out.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
    out.append(pts[-1])
    return out


def skeleton_strokes(ink, spacing=2.5):
    raw = trace_skeleton(zhang_suen(ink))
    out = []
    for s in raw:
        pts = _resample(_chaikin(_resample(s, spacing)), spacing)
        if len(pts) >= 2:
            out.append([(int(round(x)), int(round(y))) for x, y in pts])

    def order(s):
        xs = [p[0] for p in s]
        ys = [p[1] for p in s]
        return (min(ys) // 12, min(xs), min(ys), -len(s))
    return sorted(out, key=order)


# ----------------------------------------------------------------- bản đồ thời điểm lộ
def _spread_min(seed, mask, iters):
    """Lan giá trị nhỏ nhất từ điểm hạt ra các điểm mực lân cận (8 hướng), tối đa iters bước."""
    cur = seed.copy()
    for _ in range(iters):
        p = np.pad(cur, 1, constant_values=np.inf)
        h, w = cur.shape
        nb = cur
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                if dy == 1 and dx == 1:
                    continue
                nb = np.minimum(nb, p[dy:dy + h, dx:dx + w])
        new = np.where(mask, nb, np.inf)
        if np.array_equal(new, cur):
            break
        cur = new
    return cur


def _ink_plan(ink, mode):
    """Trả (thời điểm lộ 0..1 của từng điểm mực, các điểm ngòi bút theo thứ tự [(x, y)])."""
    h, w = ink.shape
    tmap = np.full((h, w), np.inf, dtype=np.float32)
    samples = []
    if not ink.any():
        return tmap, samples
    if mode == "skeleton":
        strokes = skeleton_strokes(ink)
        for s in strokes:
            samples.extend(s)
        if samples:
            n = len(samples)
            seed = np.full((h, w), np.inf, dtype=np.float32)
            xs = np.clip([p[0] for p in samples], 0, w - 1)
            ys = np.clip([p[1] for p in samples], 0, h - 1)
            tt = np.arange(n, dtype=np.float32) / max(1, n - 1)
            np.minimum.at(seed, (ys, xs), tt)               # điểm xương có mực -> mốc của nó
            tmap = _spread_min(seed, ink | np.isfinite(seed), 40)
            tmap[~ink] = np.inf
            tmap[ink & ~np.isfinite(tmap)] = 1.0              # mực không nối với xương: hiện cuối
            return tmap, samples
        mode = "grid"                                        # không có xương -> dùng lưới

    e = max(4, int(round(max(w, h) / 100.0)))
    rows, cols = -(-h // e), -(-w // e)
    pad = np.zeros((rows * e, cols * e), dtype=bool)
    pad[:h, :w] = ink
    blocks = pad.reshape(rows, e, cols, e).transpose(0, 2, 1, 3)
    active = blocks.any(axis=(2, 3))
    path = grid_path(active)
    if not path:
        return tmap, samples
    step = max(1.0, e / 4.0)
    cell_first = {}
    prev = None
    for cell in path:
        cx, cy = cell[1] * e + e // 2, cell[0] * e + e // 2
        if prev is not None and max(abs(cell[0] - prev[0]), abs(cell[1] - prev[1])) <= 1:
            px, py = samples[-1]
            k = max(1, int(math.hypot(cx - px, cy - py) / step))
            for s in range(1, k + 1):
                samples.append((px + (cx - px) * s // k, py + (cy - py) * s // k))
        else:
            samples.append((cx, cy))                         # nhấc bút
        cell_first.setdefault(cell, len(samples) - 1)
        prev = cell
    n = max(1, len(samples) - 1)
    ctime = np.full((rows, cols), np.inf, dtype=np.float32)
    for (r, c), k in cell_first.items():
        ctime[r, c] = k / n
    full = np.repeat(np.repeat(ctime, e, axis=0), e, axis=1)[:h, :w]
    tmap = np.where(ink, full, np.inf).astype(np.float32)
    return tmap, [(min(x, w - 1), min(y, h - 1)) for x, y in samples]


def _wipe_plan(ink):
    """Bản đồ tô màu kiểu contour-wipe: mép lộ chạy từ trên xuống, gợn sóng theo x, chậm lại
    ở đường viền (trường cản = mực nở ra + làm mờ + kéo bóng xuống dưới). Trả giá trị 0..1:
    điểm lộ khi ease(tiến độ tô) >= giá trị."""
    h, w = ink.shape
    spread = int(np.clip(min(w, h) // 32, 3, 17)) | 1
    dil = Image.fromarray(ink.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(spread))
    blur = max(1, int(round(min(w, h) / 220.0)))
    res = np.asarray(dil.filter(ImageFilter.GaussianBlur(blur / 2.0)), dtype=np.float32)
    peak = float(res.max())
    res = res / peak if peak > 1e-6 else np.zeros_like(res)
    for r in range(1, h):
        np.maximum(res[r], res[r - 1] * WIPE_DECAY, out=res[r])
    xs = np.arange(w, dtype=np.float32)
    wave = np.sin(xs / max(24.0, w / 20.0)) + 0.35 * np.sin(xs / max(8.0, w / 72.0) + 1.7)
    delay = float(np.clip(h * WIPE_DELAY_RATIO, 12, 52))
    sweep = h + 2 * delay
    ys = np.arange(h, dtype=np.float32)[:, None]
    # bản gốc: lộ khi y <= ease(p)*sweep - delay + wave - res*delay
    return np.clip((ys - wave[None, :] + res * delay + delay) / sweep, 0.0, 1.0)


def _ease_sine(q):
    return 0.5 - 0.5 * math.cos(math.pi * q)


def _to_L(values01, size, resample):
    """Bản đồ 0..1 (inf = không bao giờ) -> ảnh L 1..255 (255 = cuối cùng), co về kích thước render."""
    v = np.where(np.isfinite(values01), np.clip(values01, 0.0, 1.0), 1.0)
    im = Image.fromarray((1 + np.round(v * 254)).astype(np.uint8))
    return im.resize(size, resample)


_LUTS = {}


def _le_lut(k):
    """Bảng ngưỡng: 255 nếu giá trị <= k."""
    if k not in _LUTS:
        _LUTS[k] = [255 if i <= k else 0 for i in range(256)]
    return _LUTS[k]


def _ink_mask(rgba, paper, k):
    """Nét mực = điểm tối hơn trung bình lân cận (ngưỡng thích nghi kiểu adaptiveThreshold),
    bỏ nền giấy và chấm lẻ. k: hệ số phóng của ảnh so với px logic."""
    a = rgba[..., 3:4] / 255.0
    rgb = rgba[..., :3] * a + 255.0 * (1 - a)
    gray = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    ink = gray < _gauss(gray, ADAPT_SIGMA * k) - ADAPT_C
    ink &= paper < 0.6                                       # không lấy nhiễu trên nền giấy
    h, w = ink.shape
    p = np.pad(ink, 1)                                       # chấm lẻ (nhiễu JPEG): cần >= 2 lân cận
    nbc = sum(p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w].astype(np.uint8)
              for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx)
    return ink & (nbc >= 2)


class _Prepared(object):
    __slots__ = ("pos", "size", "color", "content", "ink_alpha", "ink_t", "col_t",
                 "col_t_work", "samples", "work_to_logic", "origin", "wsize", "row_lo", "row_hi")


def prepare(spec, scale, theme):
    """Tính một lần mọi thứ cho phần tử ảnh ở một scale; có đệm theo (file, khung, scale, nét)."""
    path = resolve_path(spec)
    x, y = float(spec.get("x", 0)), float(spec.get("y", 0))
    bw, bh = float(spec.get("w", 480)), float(spec.get("h", 480))
    mode = spec.get("ink", "grid")
    bg = tuple(theme["bg"])
    ink_col = tuple(theme["ink"])
    key = (path, os.path.getmtime(path), x, y, bw, bh, round(scale, 4), mode, bg, ink_col)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]

    src = _load_rgba(path)
    k = min(bw / src.width, bh / src.height)                 # vừa khung, giữ tỉ lệ
    fw, fh = src.width * k, src.height * k
    ox, oy = x + (bw - fw) / 2.0, y + (bh - fh) / 2.0

    # --- lớp màu ở độ phân giải render
    rw, rh = max(1, int(round(fw * scale))), max(1, int(round(fh * scale)))
    big = np.asarray(src.resize((rw, rh), Image.LANCZOS), dtype=np.float32)
    paper = _paperness(big[..., :3], big[..., 3])
    content = np.clip((1.0 - paper) * 255.0, 0, 255).astype(np.uint8)
    # điểm "nửa giấy" pha sẵn về màu giấy để mép ảnh không có viền trắng
    a = (big[..., 3:4] / 255.0)
    rgb = big[..., :3] * a + np.array(bg, dtype=np.float32) * (1 - a)
    color = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")

    # --- phân tích ở độ phân giải làm việc (px logic, tối đa WORK_MAX)
    ws = min(1.0, WORK_MAX / max(fw, fh))
    ww, wh = max(8, int(round(fw * ws))), max(8, int(round(fh * ws)))
    small = np.asarray(src.resize((ww, wh), Image.LANCZOS), dtype=np.float32)
    sa = small[..., 3:4] / 255.0
    srgb = small[..., :3] * sa + 255.0 * (1 - sa)
    ink = _ink_mask(small, _paperness(srgb, small[..., 3]), 1.0)

    ink_t, samples = _ink_plan(ink, mode)
    col_t = _wipe_plan(ink)

    pr = _Prepared()
    pr.pos = (int(round(ox * scale)), int(round(oy * scale)))
    pr.size = (rw, rh)
    pr.color = color
    pr.content = Image.fromarray(content, "L")
    # nét mực hiển thị tính lại ở độ phân giải render (nét liền, sắc); thời điểm lộ lấy từ bản
    # đồ ở độ phân giải làm việc, nới ra 2 điểm để phủ cả nét mảnh chỉ có ở bản lớn
    pr.ink_alpha = Image.fromarray(_ink_mask(big, paper, scale).astype(np.uint8) * 255)
    ink_t = _spread_min(ink_t, np.ones_like(ink), 2)
    pr.ink_t = _to_L(ink_t, (rw, rh), Image.NEAREST)
    pr.col_t = _to_L(col_t, (rw, rh), Image.BILINEAR)
    ct = np.asarray(pr.col_t)
    # mép tô màu chạy từ trên xuống: hàng nào đã lộ hết / chưa lộ chút nào thì khỏi xử lý từng điểm
    pr.row_lo = np.minimum.accumulate(ct.min(axis=1)[::-1])[::-1]   # min của hàng r..cuối
    pr.row_hi = np.maximum.accumulate(ct.max(axis=1))                # max của hàng 0..r
    pr.col_t_work = col_t
    pr.samples = samples
    pr.work_to_logic = 1.0 / ws
    pr.origin = (ox, oy)
    pr.wsize = (ww, wh)
    _CACHE[key] = pr
    while len(_CACHE) > CACHE_MAX:
        _CACHE.popitem(last=False)
    return pr


# ----------------------------------------------------------------- vẽ một khung
def local_progress(el, t):
    """Tiến độ riêng của ảnh (0..1) từ tiến độ cả phần tử, tính cả "delay" của spec."""
    st = el.strokes[0]
    now = t * el.duration()
    return max(0.0, min(1.0, (now - st.delay) / st.dur)) if st.dur > 0 else 1.0


def draw_image(draw, el, t, scale, theme):
    """Vẽ phần tử ảnh ở tiến độ t lên ảnh của `draw`. Trả về vị trí ngòi bút (px logic) khi
    đang vẽ, None khi chưa bắt đầu / đã xong."""
    q = local_progress(el, t)
    if q <= 0.0:
        return None
    pr = prepare(el.spec, scale, theme)
    img = draw._image
    if q >= 1.0:
        img.paste(pr.color, pr.pos, pr.content)
        return None
    frac = INK_FRAC if pr.samples else 0.0                  # ảnh không có nét: chỉ tô màu
    qi = min(1.0, q / frac) if frac else 1.0
    qc = max(0.0, (q - frac) / (1.0 - frac))
    x0, y0 = pr.pos
    rw, rh = pr.size
    if qc <= 0.0:
        ki = int(qi * 254) + 1
        inkmask = ImageChops.multiply(pr.ink_t.point(_le_lut(ki)), pr.ink_alpha)
        img.paste(tuple(theme["ink"]), (x0, y0, x0 + rw, y0 + rh), inkmask)
    else:
        # nét mực đã lên đủ; chia 3 dải: [0, a) đã tô màu xong, [a, b) mép đang lộ, [b, cuối) chỉ có mực
        kc = int(_ease_sine(qc) * 254) + 1
        a = int(np.searchsorted(pr.row_hi, kc, side="right"))
        b = int(np.searchsorted(pr.row_lo, kc, side="right"))
        if a > 0:
            img.paste(pr.color.crop((0, 0, rw, a)), (x0, y0), pr.content.crop((0, 0, rw, a)))
        if b > a:
            band = (0, a, rw, b)
            rev = pr.col_t.crop(band).point(_le_lut(kc))
            inkmask = ImageChops.subtract(pr.ink_alpha.crop(band), rev)   # màu đã lộ thì che mực
            img.paste(tuple(theme["ink"]), (x0, y0 + a, x0 + rw, y0 + b), inkmask)
            img.paste(pr.color.crop(band), (x0, y0 + a), ImageChops.multiply(rev, pr.content.crop(band)))
        if b < rh:
            img.paste(tuple(theme["ink"]), (x0, y0 + b, x0 + rw, y0 + rh), pr.ink_alpha.crop((0, b, rw, rh)))

    ox, oy = pr.origin
    s = pr.work_to_logic
    if qc <= 0.0:
        if not pr.samples:
            return None
        sx, sy = pr.samples[int(round(qi * (len(pr.samples) - 1)))]
        return (ox + sx * s, oy + sy * s)
    # tô màu: ngòi bút quét qua lại theo mép màu đang lộ (như bản gốc)
    ww, wh = pr.wsize
    lanes = qc * COLOR_SWEEPS
    lane = _ease_sine(lanes % 1.0)
    fwd = int(lanes) % 2 == 0
    cx = int((lane if fwd else 1.0 - lane) * (ww - 1))
    col = np.nonzero(pr.col_t_work[:, cx] <= _ease_sine(qc))[0]
    cy = int(col[-1]) if col.size else 0
    return (ox + cx * s, oy + cy * s)
