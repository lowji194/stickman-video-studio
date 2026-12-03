# -*- coding: utf-8 -*-
"""
Prompt -> kịch bản + phân cảnh (storyboard)
==========================================
Gọi Claude để viết lời đọc và bố cục hình cho từng cảnh, rồi kiểm tra bằng chính
engine vẽ (dựng thử từng phần tử, đo khung bao, dò cue trong lời đọc). Lỗi được gửi
lại cho Claude sửa tối đa REPAIR_ROUNDS lần; phần còn sót thì tự vá an toàn.

Gọi Claude qua core/claude.py, hai cách:
  * "api"  —— Anthropic SDK, cần ANTHROPIC_API_KEY (hoặc key lưu trong cài đặt app)
  * "cli"  —— Claude Code (`claude -p`) đã đăng nhập trên máy, không cần key
"""
import datetime
import json
import math
import os
import random
import unicodedata
import re

from core import brand as brand_kit, claude, story, visual
import tts
from .engine import SKILL_SCRIPTS  # đồng thời đưa skill/scripts vào sys.path
from sketch import THEMES, build_element  # noqa: E402
import timeline as tl_mod  # noqa: E402
import brands  # noqa: E402
import sfx as sfx_lib  # noqa: E402
from stickman_style import MOODS, POSES, HAIR, MOTIONS, SCENES

REPAIR_ROUNDS = 2
SVG_DIR = os.path.join(os.path.dirname(SKILL_SCRIPTS), "assets", "svg")


def _system_prompt():
    """Prompt hệ thống + danh sách hình SVG và tiếng hiện có (thêm vào thư mục là Claude dùng được ngay)."""
    names = sorted(f[:-4] for f in os.listdir(SVG_DIR) if f.endswith(".svg")) if os.path.isdir(SVG_DIR) else []
    with open(os.path.join(os.path.dirname(__file__), "prompts", "storyboard.md"), encoding="utf-8") as f:
        text = f.read().replace("{SVG_NAMES}", ", ".join(names)).replace("{SFX_LIST}", sfx_lib.prompt_list())
    catalog = "\nAllowed moods: " + ", ".join(MOODS) + "\nAllowed poses: " + ", ".join(POSES) + "\nAllowed motions: " + ", ".join(MOTIONS) + "\nScene presets: " + ", ".join(SCENES) + "\nHair: " + ", ".join(HAIR)
    return text + "\n\n" + visual.rules() + catalog


SYSTEM_PROMPT = _system_prompt()
# Phần của prompts/storyboard.md nói về LỜI (chặng viết lời dùng lại, khỏi chép hai nơi)
STORY_SECTIONS = ("Retention structure", "Voice and audience", "Characters and point of view", "Ads and brands",
                  "Natural Vietnamese")


def story_guide():
    """Hướng dẫn chặng viết lời: prompts/story.md (giọng kể + kịch bản mẫu) + các mục về lời trong
    prompts/storyboard.md."""
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "prompts", "story.md"), encoding="utf-8") as f:
        guide = f.read().strip()
    with open(os.path.join(here, "prompts", "storyboard.md"), encoding="utf-8") as f:
        sections = re.split(r"(?m)^(?=## )", f.read())
    keep = [sec.strip() for sec in sections if sec.startswith("## ") and sec[3:].startswith(STORY_SECTIONS)]
    return guide + "\n\n" + "\n\n".join(keep)

ELEMENT_TYPES = ["text", "title", "box", "arrow", "line", "stick", "checklist", "clock",
                 "house", "bubble", "chart", "stairs", "doc", "plane", "motorbike", "heart",
                 "money", "calendar", "pin", "spiral", "svg", "icon", "logo", "screen", "scene"]

# params là chuỗi JSON: các loại phần tử có tham số khác nhau, gói chung một chuỗi giúp
# schema gọn (structured outputs giới hạn số trường tuỳ chọn / kiểu hợp)
SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "shots": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "voice_text": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "captions": {"type": "array", "items": {"type": "string"}},
                    "emotion": {"type": "string"},
                    "elements": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "type": {"type": "string", "enum": ELEMENT_TYPES},
                                "cue": {"type": "string"},
                                "params": {"type": "string"},
                            },
                            "required": ["type", "cue", "params"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["voice_text", "keywords", "captions", "emotion", "elements"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "shots"],
    "additionalProperties": False,
}

COLORS = {"ink": [40, 40, 42], "accent": [214, 88, 44], "warn": [200, 58, 48],
          "green": [52, 150, 84], "blue": [58, 111, 208], "muted": [128, 128, 132]}
FILLS = {"peach": [248, 216, 190], "yellow": [250, 238, 180], "green": [212, 238, 206],
         "lilac": [228, 214, 246], "pink": [245, 196, 196], "blue": [214, 228, 248]}
SAFE = (40, 130, 1040, 1395)     # vùng được vẽ (chừa header và phụ đề)
# Ký tự font vẽ tay không có (mũi tên, emoji, ký hiệu): engine vẽ ra ô trống hoặc bỏ mất
NO_GLYPH = re.compile(r"[^\w\s.,!?:;%+\-–—/()\"'“”‘’…&·•×=#@$₫]")
SYLLABLES_PER_SEC = 4.0
SECONDS_PER_SHOT = 5.5           # mỗi trang 4–7 giây lời đọc: hình mới hiện liên tục, ít lần lau trang
HOOK_MAX_SYLLABLES = 16          # câu hook (câu đầu của cảnh 1) đọc xong trong ~3–4 giây (~15 tiếng)
SHOT_MIN_SYLLABLES = 12          # ngắn hơn nữa thì trang vừa vẽ đã bị lau, nghe giật cục
SHOT_MAX_SYLLABLES = 30
HOOK_TEXT_TYPES = ("title", "text")

TREND_PROMPT = """Hôm nay là %s. Mình sắp viết kịch bản video ngắn dọc (TikTok, Reels, Shorts) tiếng Việt cho giới trẻ về chủ đề:

%s

Hãy tìm trên web những gì ĐANG hot với giới trẻ Việt Nam trong vài tuần gần đây và liên quan tới chủ đề này: trend, meme, câu nói/cách nói đang viral, format video đang được dùng nhiều, sự kiện hoặc tranh luận đang được bàn tán.

Trả lời bằng 3–6 gạch đầu dòng tiếng Việt, mỗi dòng: trend là gì, vì sao hợp với chủ đề, gợi ý dùng trong lời đọc hoặc hình vẽ. Chỉ ghi điều tìm thấy được nguồn gần đây; không chắc còn hot thì bỏ. Không có trend nào liên quan thì nói rõ là không có. Không viết gì khác ngoài các gạch đầu dòng."""


StoryboardError = claude.ClaudeError
available_providers = claude.available_providers


def trend_notes(topic, provider, api_key=None):
    """Tra cứu trend giới trẻ liên quan tới chủ đề (tìm kiếm web). Trả về ghi chú, hoặc "" nếu
    không tìm được — viết kịch bản vẫn chạy tiếp, chỉ thiếu thông tin trend mới."""
    prompt = TREND_PROMPT % (datetime.date.today().strftime("%d/%m/%Y"), topic.strip())
    return claude.research(prompt, provider, api_key)


def call_claude(messages, provider, api_key=None, schema=SCHEMA, purpose="Thiết kế hình từng cảnh"):
    return claude.structured(messages, SYSTEM_PROMPT, schema, provider, api_key, purpose=purpose)


# ----------------------------------------------------------------- chuẩn hoá + kiểm tra
def _norm(s):
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"[\s,.!?;:…\"'“”‘’()\-–—]", "", s)


def to_spec(el):
    """Phần tử từ Claude ({type, cue, params-chuỗi}) -> spec cho engine vẽ."""
    try:
        params = json.loads(el.get("params") or "{}")
    except ValueError as exc:
        raise ValueError("params không phải JSON hợp lệ (%s)" % exc)
    if not isinstance(params, dict):
        raise ValueError("params phải là một object JSON")
    spec = {"type": el["type"]}
    for k, v in params.items():
        if k.endswith("color") and isinstance(v, str):
            v = COLORS.get(v, COLORS["ink"])
        elif k == "fill" and isinstance(v, str):
            v = FILLS.get(v, FILLS["yellow"])
        spec[k] = v
    if spec["type"]=="stick":
        spec.setdefault("style","story")
        for key,values in (("mood",MOODS),("pose",POSES),("hair",HAIR),("motion",MOTIONS)):
            if key in spec and spec[key] not in values:
                raise ValueError("Invalid %s: %s" % (key,spec[key]))
        frames=spec.get("keyframes",[])
        if not isinstance(frames,list) or len(frames)>8:
            raise ValueError("keyframes must be a list of at most 8 events")
        for frame in frames:
            if not isinstance(frame,dict) or not isinstance(frame.get("at"),(int,float)) or not 0<=frame["at"]<=30:
                raise ValueError("Invalid keyframe time")
            for key,values in (("mood",MOODS),("pose",POSES),("motion",MOTIONS)):
                if key in frame and frame[key] not in values:
                    raise ValueError("Invalid keyframe %s" % key)
        if spec.get("h") is not None and not 100<=float(spec["h"])<=1050:
            raise ValueError("Stickman height must be 100–1050")
    if spec.get("camera") not in (None,"zoom_in","zoom_out","pan_left","pan_right","closeup"):
        raise ValueError("Invalid camera")
    if el.get("cue"):
        spec["cue"] = el["cue"]
    return spec


def _bbox(element):
    xs, ys = [], []
    for st in element.strokes:
        for x, y in st.pts:
            xs.append(x)
            ys.append(y)
    for tr in element.texts:
        w = len(tr.text) * tr.size * 0.5
        x0 = tr.x - w / 2 if tr.align == "center" else tr.x
        xs += [x0, x0 + w]
        ys += [tr.y, tr.y + tr.size * 1.2]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def check(board):
    """Trả về (danh sách cảnh đã đổi sang spec, danh sách lỗi dạng chữ)."""
    errors, shots = [], []
    theme = THEMES["vi"]
    if not board.get("shots"):
        return [], ["Không có cảnh nào."]
    for si, shot in enumerate(board["shots"], 1):
        voice = shot.get("voice_text", "").strip()
        if not voice:
            errors.append("Cảnh %d: voice_text trống." % si)
        net = _norm(voice)
        secs = max(1.0, len(voice.split()) / SYLLABLES_PER_SEC)
        specs, pos = [], 0
        people=[]
        for ei, el in enumerate(shot.get("elements", []), 1):
            where = "Cảnh %d, phần tử %d (%s)" % (si, ei, el.get("type"))
            try:
                spec = to_spec(el)
                built = build_element(spec, theme, random.Random(1))
            except Exception as exc:                       # noqa: BLE001
                errors.append("%s: không dựng được: %s" % (where, exc))
                continue
            bb = _bbox(built)
            if bb and (bb[0] < SAFE[0] or bb[1] < SAFE[1] or bb[2] > SAFE[2] or bb[3] > SAFE[3]):
                errors.append("%s: tràn khỏi vùng vẽ (khung bao x %d–%d, y %d–%d; cho phép x %d–%d, y %d–%d)."
                              % (where, bb[0], bb[2], bb[1], bb[3], SAFE[0], SAFE[2], SAFE[1], SAFE[3]))
            if bb and spec.get("type")=="stick":
                for other in people:
                    overlap=max(0,min(bb[2],other[2])-max(bb[0],other[0]))*max(0,min(bb[3],other[3])-max(bb[1],other[1]))
                    smaller=max(1,min((bb[2]-bb[0])*(bb[3]-bb[1]),(other[2]-other[0])*(other[3]-other[1])))
                    if overlap/smaller>.45:
                        errors.append("%s: two characters overlap too much; separate their positions." % where)
                people.append(bb)
            # "items" / "lines" là danh sách chữ ở một số loại, nhưng là số dòng ở loại khác (doc: lines = 4)
            words = [spec.get("text")] + [w for k in ("items", "lines") if isinstance(spec.get(k), list)
                                          for w in spec[k]]
            bad = sorted({ch for w in words if isinstance(w, str) for ch in NO_GLYPH.findall(w)})
            if bad:
                errors.append("%s: chữ có ký tự font vẽ tay không vẽ được (%s); viết bằng chữ, hoặc vẽ mũi tên "
                              "bằng phần tử arrow." % (where, " ".join(bad)))
            cue = spec.get("cue")
            if cue:
                p = net.find(_norm(cue), pos)
                if p < 0:
                    errors.append("%s: cue \"%s\" không có trong voice_text hoặc sai thứ tự." % (where, cue))
                else:
                    pos = p + len(_norm(cue))
            errors += sfx_errors(where, spec)
            specs.append(spec)
        if len(specs) > math.ceil(secs * 0.6) + 1:
            errors.append("Cảnh %d: %d phần tử là quá nhiều cho khoảng %.0f giây lời đọc; bớt phần tử hoặc tách cảnh."
                          % (si, len(specs), secs))
        for kw in shot.get("keywords", []):
            if _norm(kw) not in net:
                errors.append("Cảnh %d: keyword \"%s\" không có trong voice_text." % (si, kw))
        errors += caption_errors(si, voice, shot.get("captions")) + pacing_errors(si, voice, specs)
        shots.append({"voice_text": voice, "keywords": shot.get("keywords", []),
                      "captions": shot.get("captions") or [], "emotion": tts.clean_tags(shot.get("emotion")),
                      "elements": specs})
    return shots, errors


def sfx_errors(where, spec):
    q = spec.get("sfx_search")
    if q is not None and (not isinstance(q, str) or not 2 <= len(q.strip()) <= 60):
        return ["%s: sfx_search là một cụm từ tìm kiếm ngắn (2–60 ký tự)." % where]
    sid = spec.get("sfx")
    if not sid:
        spec.pop("sfx", None)
        return []
    if not isinstance(sid, str) or not (sid in sfx_lib.catalog() or sid.startswith(sfx_lib.CUSTOM_PREFIX)):
        return ["%s: sfx \"%s\" không có trong danh sách tiếng; dùng đúng id trong mục Sound effects." % (where, sid)]
    if spec.get("sfx_at") not in (None, "start", "end", "after"):
        return ["%s: sfx_at phải là \"start\", \"end\" hoặc \"after\"." % where]
    return []


def _params(el):
    try:
        v = json.loads(el.get("params") or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def character_errors(board):
    """Nhân vật có tên trên hình phải được lời đọc giới thiệu (ở cảnh đó hoặc trước đó)."""
    errors, said = [], ""
    identity={}
    shots=board.get("shots") or []
    if len(shots)>=3:
        count=sum(any(e.get("type")=="stick" for e in shot.get("elements",[])) for shot in shots)
        if count < math.ceil(len(shots)*.85):
            errors.append("Storytelling: show a stick figure in at least 85%% of shots; currently %d/%d. Do not replace characters with text-only shots." % (count,len(shots)))
    for si, shot in enumerate(board.get("shots") or [], 1):
        said += " " + _norm(shot.get("voice_text") or "")
        for el in shot.get("elements") or []:
            if el.get("type") != "stick":
                continue
            p=_params(el)
            cid=p.get("character_id")
            if cid:
                style=tuple(json.dumps(p.get(k),sort_keys=True) for k in ("hair","glasses","shirt","shirt_color","tie"))
                if cid in identity and identity[cid]!=style:
                    errors.append("Cảnh %d: character_id %s changes appearance; keep hair, glasses, clothing and colors consistent." % (si,cid))
                identity.setdefault(cid,style)
            label = str(p.get("text") or "").strip()
            if len(_norm(label)) >= 2 and _norm(label) not in said:
                errors.append("Cảnh %d: nhân vật “%s” hiện trên hình nhưng lời đọc chưa hề nhắc tới. Giới thiệu "
                              "nhân vật trong lời đọc ngay lần đầu xuất hiện (vd. “%s, sinh viên năm hai, …”), "
                              "hoặc bỏ tên dưới chân nếu đây là người xem/người kể." % (si, label, label))
    return errors


def brand_errors(board, brand):
    """Video quảng cáo: logo phải xuất hiện, và cảnh cuối (lời kêu gọi) phải có logo."""
    shots = board.get("shots") or []
    if not brand or not shots:
        return []
    b = brands.load(brand)
    has = [any(el.get("type") == "logo" for el in s.get("elements") or []) for s in shots]
    errors = []
    if not any(has):
        errors.append("Video quảng cáo %s nhưng chưa cảnh nào có logo (type \"logo\", brand \"%s\"). Đặt logo ở "
                      "cảnh giới thiệu sản phẩm và ở cảnh cuối." % (b["name"], brand))
    elif not has[-1]:
        errors.append("Cảnh cuối là lời kêu gọi tải/dùng %s: phải có logo (type \"logo\") để người xem nhớ "
                      "thương hiệu." % b["name"])
    if not any(_norm(b["name"]) in _norm(s.get("voice_text") or "") for s in shots):
        errors.append("Lời đọc chưa nhắc tên %s lần nào." % b["name"])
    return errors


def structure_errors(board, fixed_text=False):
    """Lỗi so với cấu trúc giữ chân người xem (hook, nhịp cảnh) — xem prompts/storyboard.md.
    fixed_text: lời đọc do người dùng thu sẵn, chỉ kiểm tra phần hình."""
    shots = board.get("shots") or []
    if not shots:
        return []
    errors = []
    first = shots[0].get("elements") or []
    if not first or first[0].get("type") not in HOOK_TEXT_TYPES:
        errors.append("Cảnh 1 (hook): phần tử đầu tiên phải là chữ hook trên màn hình (type \"title\" hoặc "
                      "\"text\", tối đa 6 chữ, cỡ 80–130, cue ở những chữ đầu câu) vì nhiều người xem tắt tiếng.")
    if fixed_text:
        return errors
    return errors + [e.replace("Viết lại câu cho tự nhiên.", "Viết lại câu cho tự nhiên, cue và keywords phải khớp "
                                                               "câu mới.")
                     for e in text_errors([s.get("voice_text") or "" for s in shots])]


def text_errors(lines, target=None):
    """Lỗi của LỜI đọc (mỗi dòng một cảnh): chuẩn lời chung (giọng máy, hook dài, kết bỏ lửng — core/story.lint) +
    cảnh quá dài/ngắn, sai số cảnh."""
    if not lines:
        return ["Chưa có lời đọc."]
    errors = story.lint(lines, "Cảnh", HOOK_MAX_SYLLABLES)
    for si, line in enumerate(lines, 1):
        n = len(line.split())
        if n > SHOT_MAX_SYLLABLES:
            errors.append("Cảnh %d: %d tiếng là quá dài (tối đa %d); tách thành hai cảnh."
                          % (si, n, SHOT_MAX_SYLLABLES))
        elif 1 < si < len(lines) and n < SHOT_MIN_SYLLABLES:
            errors.append("Cảnh %d: %d tiếng là quá ngắn, trang vừa vẽ đã bị lau (tối thiểu %d); gộp với cảnh "
                          "kề bên thành một nhịp kể liền mạch." % (si, n, SHOT_MIN_SYLLABLES))
    if target and not 0.7 * target <= len(lines) <= 1.4 * target:
        errors.append("Có %d cảnh, video cần khoảng %d cảnh (mỗi cảnh 16–28 tiếng): viết lại cho đúng độ dài."
                      % (len(lines), target))
    return errors


CAPTION_MAX_SYLLABLES = 8
SPEAK_RATE = 4.3                  # tiếng/giây ước lượng (Edge ~4,2) để thử lịch vẽ trước khi có giọng
MAX_DRAW_SPEED = 1.8              # vẽ nhanh hơn mức này là nét chạy vội: phải bớt hình


def pacing_errors(si, voice, specs):
    """Chạy thử lịch vẽ (timeline.py) với giọng ước lượng: hình phải vẽ xong trước khi lời hết
    (người xem kịp nhìn trọn bức vẽ) mà không phải tăng tốc quá MAX_DRAW_SPEED."""
    toks = voice.split()
    if not toks or not specs:
        return []
    words = [{"w": t, "t": round(i / SPEAK_RATE, 3), "d": round(1 / SPEAK_RATE, 3)} for i, t in enumerate(toks)]
    secs = len(toks) / SPEAK_RATE
    try:
        tl = tl_mod.build_timeline({"theme": "vi", "seed": 1, "elements": specs},
                                   {"words": words, "duration": secs + 0.15})
    except Exception:                                              # noqa: BLE001 — lỗi dựng hình đã báo ở check()
        return []
    end = max(it["start"] + it["dur"] for it in tl["items"])
    need = sum(it["natural"] for it in tl["items"])
    if tl["speed"] > MAX_DRAW_SPEED:
        return ["Cảnh %d: các hình cần %.1f giây để vẽ nhưng lời đọc chỉ khoảng %.1f giây, nét phải chạy nhanh "
                "%.1f lần. Bớt một hình hoặc bớt chữ trên hình (màn hình app, logo vẽ lâu nhất), hoặc nói dài hơn."
                % (si, need, secs, tl["speed"])]
    if end > secs - tl_mod.DONE_BEFORE + 0.25:
        return ["Cảnh %d: hình cuối vẽ xong lúc %.1f giây mà lời đọc hết lúc %.1f giây, người xem không kịp nhìn "
                "trọn bức vẽ. Đặt cue của các hình sớm hơn trong câu (hình cuối cue ở khoảng giữa câu), hoặc bớt hình."
                % (si, end, secs)]
    return []


def caption_errors(si, voice, captions):
    """Cụm phụ đề phải ghép lại đúng nguyên văn lời đọc, mỗi cụm vừa một dòng."""
    if not captions:
        return ["Cảnh %d: thiếu captions (lời đọc chia thành các cụm phụ đề theo nghĩa)." % si]
    joined = " ".join(c.strip() for c in captions).split()
    if [unicodedata.normalize("NFC", t) for t in joined] != [unicodedata.normalize("NFC", t) for t in voice.split()]:
        return ["Cảnh %d: captions ghép lại phải đúng nguyên văn voice_text (cả dấu câu), chỉ khác chỗ ngắt cụm."
                % si]
    long = [c for c in captions if len(c.split()) > CAPTION_MAX_SYLLABLES]
    if long:
        return ["Cảnh %d: cụm phụ đề “%s” dài %d tiếng, tối đa %d; ngắt ở ranh giới nghĩa gần nhất."
                % (si, long[0], len(long[0].split()), CAPTION_MAX_SYLLABLES)]
    return []


def _thin_sfx(shots):
    """Tiếng hiệu ứng thưa và tự nhiên: mỗi cảnh tối đa 1 tiếng, cả video khoảng 1 tiếng / 3 cảnh (ít nhất 2),
    tối đa 1 câu meme có lời. Thừa thì bỏ: giữ tiếng của hook (đầu) và của đoạn kết, phần còn lại rải đều
    ở giữa — không bắt Claude viết lại cho đỡ chậm."""
    def off(spec):
        for k in ("sfx", "sfx_search", "sfx_at"):
            spec.pop(k, None)

    cands, memes = [], 0                           # (cảnh, phần tử) — mỗi cảnh một tiếng đầu tiên
    for si, shot in enumerate(shots):
        found = False
        for spec in shot["elements"]:
            if not (spec.get("sfx") or spec.get("sfx_search")):
                continue
            meme = spec.get("sfx_at") == "after" or sfx_lib.spoken(spec.get("sfx") or "")
            if found or (meme and memes >= 1):
                off(spec)
                continue
            found, memes = True, memes + meme
            cands.append((si, spec))
    budget = max(2, round(len(shots) / 3.0))
    if len(cands) <= budget:
        return
    if budget == 1:
        keep = {0}
    else:                                          # đầu, cuối và các điểm cách đều giữa hai đầu
        keep = {round(j * (len(cands) - 1) / (budget - 1)) for j in range(budget)}
    for j, (_, spec) in enumerate(cands):
        if j not in keep:
            off(spec)


def _patch(shots):
    """Vá phần còn sai sau các vòng sửa: bỏ cue/keyword không khớp để không hỏng đồng bộ."""
    for shot in shots:
        net = _norm(shot["voice_text"])
        pos = 0
        for spec in shot["elements"]:
            cue = spec.get("cue")
            if cue:
                p = net.find(_norm(cue), pos)
                if p < 0:
                    spec.pop("cue")
                else:
                    pos = p + len(_norm(cue))
        for spec in shot["elements"]:
            if sfx_errors("", spec):
                spec.pop("sfx", None)
                spec.pop("sfx_search", None)
                spec.pop("sfx_at", None)
        shot["keywords"] = [k for k in shot["keywords"] if _norm(k) in net]
        if caption_errors(0, shot["voice_text"], shot.get("captions")):
            shot["captions"] = []                 # lệch lời đọc: engine tự chia cụm
    _thin_sfx(shots)
    return shots


SHOT_SCHEMA = SCHEMA["properties"]["shots"]["items"]


def to_claude(spec):
    """Spec của engine -> dạng phần tử Claude trả về ({type, cue, params-chuỗi})."""
    params = {k: v for k, v in spec.items() if k not in ("type", "cue")}
    return {"type": spec["type"], "cue": spec.get("cue", ""), "params": json.dumps(params, ensure_ascii=False)}


# ----------------------------------------------------------------- điểm vào
def write_script(prompt, duration_sec, provider, api_key=None, feedback=None, previous_lines=None,
                 on_stage=lambda msg: None, brand=None):
    """Chặng 1 (chỉ chữ): core/story viết lời kể rồi biên tập lại -> {title, lines, plan, problems}.
    Có previous_lines + feedback = viết lại theo góp ý. brand: id bộ thương hiệu khi là video quảng cáo."""
    n_shots = max(4, round(duration_sec / SECONDS_PER_SHOT))
    ask = ("Ý tưởng video: %s\n\nThời lượng mục tiêu: khoảng %d giây (khoảng %d cảnh, mỗi cảnh một dòng lời)."
           % (prompt.strip(), duration_sec, n_shots))
    if brand:
        ask += "\n\nĐây là video quảng cáo. " + brands.prompt_block(brand)
    on_stage("Claude đang tìm trend giới trẻ liên quan…")
    notes = trend_notes(prompt, provider, api_key)
    if notes:
        ask += "\n\nGhi chú trend (vừa tra cứu hôm nay, dùng nếu hợp với câu chuyện):\n" + notes
    ask += story.feedback_block(previous_lines, feedback)
    return story.compose(ask, story_guide(), provider, api_key,
                         check=lambda lines: text_errors(lines, n_shots), on_stage=on_stage)


def generate(prompt, duration_sec, provider, api_key=None, on_stage=lambda msg: None, brand=None):
    """Viết lời rồi thiết kế hình luôn (không dừng cho người dùng sửa lời) — dùng cho thử nghiệm."""
    told = write_script(prompt, duration_sec, provider, api_key, on_stage=on_stage, brand=brand)
    board = generate_from_lines(told["lines"], provider, api_key, on_stage=on_stage, topic=prompt,
                                brand=brand, title=told["title"])
    board["story"] = {"plan": told.get("plan", ""), "edits": told.get("problems", [])}
    return board


def _fixed_text_errors(board, lines):
    """Lỗi khi Claude đổi số cảnh hoặc sửa lời đọc đã cố định."""
    errors = []
    shots = board.get("shots") or []
    if len(shots) != len(lines):
        errors.append("Phải có đúng %d cảnh (đang có %d), mỗi cảnh ứng với một đoạn lời đã cho."
                      % (len(lines), len(shots)))
    for k, (shot, line) in enumerate(zip(shots, lines), 1):
        if (shot.get("voice_text") or "").strip() != line:
            errors.append("Cảnh %d: voice_text phải giữ NGUYÊN VĂN \"%s\" (không thêm, bớt, sửa chữ hay dấu câu)."
                          % (k, line))
    return errors


def _force_lines(board, lines):
    """Vá cứng: đúng số cảnh, voice_text đúng từng chữ (cảnh thiếu thì để trống phần tử)."""
    shots = list(board.get("shots") or [])[:len(lines)]
    while len(shots) < len(lines):
        shots.append({"voice_text": "", "keywords": [], "elements": []})
    for shot, line in zip(shots, lines):
        shot["voice_text"] = line
    return dict(board, shots=shots)


def generate_from_lines(lines, provider, api_key=None, on_stage=lambda msg: None,
                        durations=None, topic=None, brand=None, title=None, note="", assets=None):
    """Thiết kế hình cho lời đọc CỐ ĐỊNH (người dùng tự thu giọng / nhập phụ đề, hoặc lời Claude vừa viết và
    biên tập xong — khi đó có title).

    lines: lời đọc từng cảnh — voice_text của cảnh i luôn bằng đúng lines[i].
    durations: (tuỳ chọn) độ dài thật của từng cảnh trong bản thu, giây.
    note: góp ý của người dùng cho phần hình (thiết kế lại cả video theo góp ý).
    assets: thương hiệu lấy logo / ảnh màn hình khi không phải video quảng cáo (core/brand.asset_brand).
    Trả về {"title", "shots": [spec...], "warnings": [...]} như generate().
    """
    lines = [re.sub(r"\s+", " ", (ln or "")).strip() for ln in lines]
    if not lines or not all(lines):
        raise StoryboardError("Lời đọc trống: cần ít nhất một đoạn lời cho mỗi cảnh.")
    listing = "\n".join(
        "%d. %s%s" % (k + 1, ln, (" (dài %.1f giây)" % durations[k]) if durations and k < len(durations) else "")
        for k, ln in enumerate(lines))
    source = ("Lời đọc đã được viết và biên tập xong" if title else
              "Lời đọc đã được người dùng thu âm sẵn")
    ask = ("%s nên KHÔNG được sửa. Video gồm đúng %d cảnh, "
           "voice_text của mỗi cảnh phải chép NGUYÊN VĂN đoạn tương ứng dưới đây (giữ cả dấu câu); "
           "chỉ thiết kế title, keywords và elements cho từng cảnh. Bỏ qua quy tắc viết lời đọc "
           "(cách viết số, tránh tiếng Anh…) vì lời đã cố định; cue và keywords vẫn phải chép đúng "
           "từ voice_text.%s\n\n%s"
           % (source, len(lines), ("\nChủ đề: %s" % topic.strip()) if topic else "", listing))
    if title:
        ask += "\n\nTiêu đề video: \"%s\" (giữ nguyên làm title)." % title
    if brand:
        ask += "\n\nĐây là video quảng cáo. " + brands.prompt_block(brand)
    ask += brand_kit.assets_block(assets, brand)
    ask += story.note_block(note)
    messages = [{"role": "user", "content": ask}]

    on_stage("Claude đang thiết kế hình cho từng cảnh…")
    board = call_claude(messages, provider, api_key)
    for rnd in range(1, REPAIR_ROUNDS + 1):
        on_stage("Đang kiểm tra bố cục từng cảnh…")
        _, errors = check(board)
        errors = (_fixed_text_errors(board, lines) + errors + structure_errors(board, fixed_text=True)
                  + character_errors(board) + [e for e in brand_errors(board, brand) if "Lời đọc" not in e])
        if not errors:
            break
        on_stage("Claude đang sửa %d lỗi (lần %d)…" % (len(errors), rnd))
        messages = messages + [
            {"role": "assistant", "content": json.dumps(board, ensure_ascii=False)},
            {"role": "user", "content": "Engine phát hiện các lỗi sau. Trả lại TOÀN BỘ storyboard đã sửa, "
                                        "giữ nguyên những gì không lỗi:\n- " + "\n- ".join(errors)},
        ]
        board = call_claude(messages, provider, api_key)
    text_errors = _fixed_text_errors(board, lines)
    shots, errors = check(_force_lines(board, lines))
    errors += character_errors(board)
    if text_errors:
        errors = ["Claude đã đổi lời đọc; app tự khôi phục lời gốc (cue không khớp sẽ bị bỏ)."] + errors
    return {"title": title or board.get("title") or (topic or lines[0])[:60], "shots": _patch(shots),
            "warnings": errors}


def edit_shot(board, index, instruction, provider, api_key=None, on_stage=lambda msg: None, brand=None,
              custom_sfx=None, assets=None):
    """Sửa một cảnh theo yêu cầu, giữ mạch với các cảnh khác. Trả về (shot spec, cảnh báo)."""
    shots = board["shots"]
    outline = "\n".join("%d. %s" % (k + 1, s["voice_text"]) for k, s in enumerate(shots))
    current = {"voice_text": shots[index]["voice_text"], "keywords": shots[index].get("keywords", []),
               "captions": shots[index].get("captions", []),
               "elements": [to_claude(e) for e in shots[index]["elements"]]}
    ask = ("Video \"%s\" gồm các cảnh (lời đọc):\n%s\n\nĐây là cảnh %d hiện tại:\n%s\n\n"
           "Người dùng muốn sửa cảnh %d: %s\n\nChỉ trả về cảnh %d đã sửa, đúng định dạng một cảnh. "
           "Giữ mạch với cảnh trước và sau; giữ nguyên những gì người dùng không yêu cầu đổi."
           % (board.get("title", ""), outline, index + 1, json.dumps(current, ensure_ascii=False),
              index + 1, instruction.strip(), index + 1))
    if brand:
        ask += "\n\nĐây là video quảng cáo. " + brands.prompt_block(brand)
    ask += brand_kit.assets_block(assets, brand)
    if custom_sfx:
        ask += ("\n\nTiếng riêng người dùng đã tải cho dự án này (dùng được như id trong danh sách tiếng): "
                + "; ".join("`%s` (%s)" % (it["id"], it["label"]) for it in custom_sfx))
    messages = [{"role": "user", "content": ask}]
    on_stage("Claude đang sửa cảnh %d…" % (index + 1))
    shot = call_claude(messages, provider, api_key, schema=SHOT_SCHEMA)
    for rnd in range(1, REPAIR_ROUNDS + 1):
        specs, errors = check({"shots": [shot]})
        if not errors:
            break
        on_stage("Claude đang sửa %d lỗi bố cục (lần %d)…" % (len(errors), rnd))
        messages = messages + [
            {"role": "assistant", "content": json.dumps(shot, ensure_ascii=False)},
            {"role": "user", "content": "Engine phát hiện các lỗi sau. Trả lại cảnh đã sửa:\n- "
                                        + "\n- ".join(errors)},
        ]
        shot = call_claude(messages, provider, api_key, schema=SHOT_SCHEMA)
    specs, errors = check({"shots": [shot]})
    return _patch(specs)[0], errors
