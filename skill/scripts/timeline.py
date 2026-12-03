# -*- coding: utf-8 -*-
"""
时间轴引擎 —— 「说到哪画到哪」
============================
把 voice.json 里的**词级时间戳**，映射到 shot.json 里每个图元的出场时刻。

规则很简单：每个图元可以声明一个 cue 词（例如 "cue": "网关"），
引擎去配音的净文本流里找到这个词第一次被念到的时间，那一刻就是它开始画的时刻。
没有 cue 的图元，顺排在它前一个图元之后。

这就是整条链最关键的一环 —— 声画同步完全自动，不需要任何人工标注。
"""
import argparse
import json
import os
import re
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sketch import THEMES, Fonts, build_element, pick_font  # noqa: E402
from voice import strip_punct  # noqa: E402


def _norm(s):
    # tiếng Việt: chuẩn hoá NFC + chữ thường để cue khớp không phân biệt hoa/thường
    import unicodedata
    return unicodedata.normalize("NFC", strip_punct(s)).lower()


def index_net_text(words):
    """把词级时间戳拼成净文本流，并记录每个字符属于第几个词。"""
    net = []
    pos2word = []
    for i, w in enumerate(words):
        n = _norm(w["w"])
        net.append(n)
        pos2word.extend([i] * len(n))
    return "".join(net), pos2word


def find_cue_time(cue, net, pos2word, words, cursor):
    """在净文本流里找 cue 词，返回 (时间, 新的游标)。找不到返回 (None, cursor)。"""
    nc = _norm(cue)
    if not nc:
        return None, cursor
    pos = net.find(nc, cursor)
    if pos < 0:
        pos = net.find(nc)          # 回退：允许非顺序出现
    if pos < 0:
        return None, cursor
    wi = pos2word[pos]
    return words[wi]["t"], pos + len(nc)


DONE_BEFORE = 0.6   # giây: nét cuối xong trước khi lời đọc hết, câu cuối được nói trên bức vẽ hoàn chỉnh
HOLD = 0.6          # giây: tối thiểu nhìn trọn bức vẽ trước khi chuyển cảnh (cảnh vẽ không kịp thì kéo dài)


def build_timeline(shot, voice_info, lead=0.14, min_gap=0.22, min_draw=0.55,
                   font_path=None, seq_gap=0.08, max_speed=2.4, done_before=DONE_BEFORE, hold=HOLD):
    """返回 {"total": 秒, "items": [...], "warning": 可选}"""
    theme = THEMES[shot.get("theme", "ink")]
    words = voice_info.get("words", [])
    total = float(voice_info.get("duration", 0.0))

    rng = random.Random(shot.get("seed", 11))
    fonts = Fonts(font_path or pick_font(shot.get("font")))
    seed=shot.get("seed",11)
    elems = [build_element(e,theme,random.Random(seed*1000+i) if e.get("motion") or e.get("keyframes") else rng) for i,e in enumerate(shot.get("elements", []))]

    net, pos2word = index_net_text(words)
    speech_end = (words[-1]["t"] + words[-1]["d"]) if words else total

    starts = []
    cued = []
    cursor = 0
    prev_start = 0.0
    for i, (spec, el) in enumerate(zip(shot.get("elements", []), elems)):
        s = None
        if el.cue and words:
            t, cursor = find_cue_time(el.cue, net, pos2word, words, cursor)
            if t is not None:
                s = max(0.0, t - lead)
        cued.append(s is not None)
        if s is None:
            s = 0.0 if i == 0 else prev_start + 0.35
        if i > 0 and s < starts[-1] + min_gap:
            s = starts[-1] + min_gap
        starts.append(round(s, 3))
        prev_start = s

    # Một cây bút: các phần tử vẽ NỐI TIẾP, không chồng nhau (bút không nhảy qua lại).
    # Mỗi phần tử bắt đầu ở thời điểm cue của nó, hoặc ngay khi phần tử trước xong.
    # Để phần tử có cue kế tiếp không bị trễ so với lời đọc, các phần tử đứng trước
    # nó chia nhau khoảng thời gian còn lại theo tỉ lệ độ dài tự nhiên, được vẽ nhanh
    # lên tối đa max_speed lần (nhanh hơn nữa thì hình "loé" ra, mất cảm giác vẽ tay).
    naturals = [el.duration() for el in elems]
    n = len(elems)
    sched, end = [], 0.0
    for i, nat in enumerate(naturals):
        s = starts[i] if i == 0 else max(starts[i], end + seq_gap)
        j = next((k for k in range(i + 1, n) if cued[k]), None)
        target = starts[j] if j is not None else speech_end - done_before
        span = range(i, j if j is not None else n)
        room = target - s - seq_gap * len(span)
        share = room * nat / (sum(naturals[k] for k in span) or 1.0)
        d = max(min(share, nat), nat / max_speed, min_draw)
        sched.append((round(s, 3), round(d, 3)))
        end = s + d
    speed = round(max(naturals[i] / sched[i][1] for i in range(n)), 2) if n else 1.0

    items = []
    for i, el in enumerate(elems):
        items.append({"i": i,
                      "start": sched[i][0],
                      "dur": sched[i][1],
                      "natural": round(naturals[i], 3),
                      "cue": el.cue,
                      "type": el.kind})

    # 密度体检：顺序画完所有元素所需时间，不应显著超过这条配音的长度。
    # 经验值：1 秒语音大约只能承载 0.5–0.6 个图元的绘制量。
    need = sum(it["natural"] for it in items)
    warn = None
    if total > 0 and need > total * 1.05:
        cap = max(1, int(total / 1.0))
        warn = ("本镜 %d 个图元需要 %.1fs 才能画完，而配音只有 %.1fs。"
                "建议拆成多镜，或把图元减到 %d 个以内。"
                % (len(items), need, total, cap))

    # Người xem phải kịp nhìn trọn bức vẽ: cảnh kéo dài tới ít nhất `hold` giây sau nét cuối
    # (âm thanh được đệm im lặng). Vẽ xong đúng hẹn thì phần này đã nằm trong lời đọc.
    if items:
        total = max(total, end + hold)
    tl = {"total": round(total, 3), "items": items, "speed": speed,
          "voice": voice_info.get("voice"), "seed": shot.get("seed", 11),
          "draw_need": round(need, 3)}
    if warn:
        tl["warning"] = warn
    return tl


def progress_at(timeline, t):
    """给定全局时间 t，返回 {元素索引: 本地进度 0..1}。"""
    out = {}
    for it in timeline["items"]:
        if t <= it["start"]:
            out[it["i"]] = 0.0
        else:
            d = it["dur"] if it["dur"] > 0 else 1.0
            out[it["i"]] = min(1.0, (t - it["start"]) / d)
    return out


def main():
    ap = argparse.ArgumentParser(description="词级时间戳 -> 图元出场时间轴")
    ap.add_argument("shot")
    ap.add_argument("voice_json")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--lead", type=float, default=0.14,
                    help="画面比声音提前多少秒出现")
    ap.add_argument("--font", default=None)
    a = ap.parse_args()

    with open(a.shot, encoding="utf-8") as f:
        shot = json.load(f)
    with open(a.voice_json, encoding="utf-8") as f:
        vinfo = json.load(f)

    tl = build_timeline(shot, vinfo, lead=a.lead, font_path=a.font)
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.voice_json)),
                                "timeline.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(tl, f, ensure_ascii=False, indent=2)

    for it in tl["items"]:
        print("  #%d %-6s start=%5.2fs dur=%5.2fs  cue=%s"
              % (it["i"], it["type"], it["start"], it["dur"], it["cue"]))
    print("tốc độ vẽ x%s" % tl.get("speed"))
    print("配音 %.2fs / 绘制需要 %.2fs -> %s"
          % (tl["total"], tl.get("draw_need", 0), out))
    if tl.get("warning"):
        print("\n[注意] " + tl["warning"])


if __name__ == "__main__":
    main()
