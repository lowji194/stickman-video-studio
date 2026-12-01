# -*- coding: utf-8 -*-
"""
Viết lời trước, dựng hình sau (dùng chung cho mọi loại video)
=============================================================
Kịch bản do một lượt Claude viết cả lời lẫn hình thường "thô": câu nọ đứng cạnh câu kia như liệt kê. Nên tách:
  1. write()  Claude chỉ viết LỜI (mỗi dòng một cảnh/câu) theo hướng dẫn kể chuyện của loại video
              (kinds/<id>/prompts/story.md) + nghề kể chuyện chung (core/prompts/story_craft.md).
  2. edit()   một lượt "biên tập viên" đọc lại toàn bộ, chỉ ra chỗ gãy mạch / sáo / thiếu cụ thể và viết lại
              (core/prompts/story_editor.md).
  3. Loại video dựng hình cho đúng các dòng lời đó (lời đã cố định).
Mỗi bước có hàm check(lines) của loại video (độ dài câu, câu móc…); lỗi gửi lại Claude sửa tối đa REPAIR_ROUNDS lần.
"""
import json
import os
import re
import unicodedata

from . import claude

HERE = os.path.dirname(os.path.abspath(__file__))
REPAIR_ROUNDS = 2

STORY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "plan": {"type": "string"},
        "lines": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "plan", "lines"],
    "additionalProperties": False,
}
EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "problems": {"type": "array", "items": {"type": "string"}},
        "title": {"type": "string"},
        "lines": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["problems", "title", "lines"],
    "additionalProperties": False,
}


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def system(kind_guide, editor=False):
    """Prompt hệ thống: hướng dẫn của loại video + nghề kể chuyện chung (+ vai biên tập viên)."""
    parts = [kind_guide.strip(), _read(os.path.join(HERE, "prompts", "story_craft.md")).strip()]
    if editor:
        parts.append(_read(os.path.join(HERE, "prompts", "story_editor.md")).strip())
    return "\n\n".join(parts)


# giọng ElevenLabs tự đọc từ tiếng Anh theo đúng chữ viết: viết sai / phiên âm kiểu Việt thì đọc sai
# ("to do list" bị đọc "to đu lít" vì "to" là từ tiếng Việt; viết "to-do list" mới rõ là cụm tiếng Anh)
VOICE_ENGLISH = (
    "Ghi chú giọng đọc: lời sẽ do một giọng đọc được cả tiếng Anh lẫn tiếng Việt thể hiện, và giọng đó đọc theo "
    "đúng mặt chữ. Từ hoặc cụm tiếng Anh nào có trong lời (tên ứng dụng, thương hiệu, thuật ngữ quen dùng như "
    "deadline, sale, meeting) phải viết đúng chính tả tiếng Anh chuẩn, đủ gạch nối và chữ hoa: \"to-do list\", "
    "\"check-in\", \"e-mail\", \"TikTok\", \"Black Friday\" — không phiên âm kiểu Việt (\"đét lai\", "
    "\"tu đu\"), không viết dính hay tách sai. Ghi chú này chỉ về cách viết, không phải lời mời dùng thêm "
    "tiếng Anh: vẫn theo đúng các quy tắc ở trên.")


def voice_block(p):
    """Ghi chú cách viết từ tiếng Anh cho bước viết lời, chỉ khi dự án đọc bằng giọng tự đọc tiếng Anh."""
    import tts
    from .settings import project_tts
    return "\n\n" + VOICE_ENGLISH if tts.native_english(project_tts(p)["provider"]) else ""


def _clean(board):
    lines = [" ".join(str(x).split()) for x in board.get("lines") or []]
    return dict(board, lines=[x for x in lines if x])


def _repair(messages, out, sys_prompt, schema, provider, api_key, check, on_stage, purpose):
    for rnd in range(1, REPAIR_ROUNDS + 1):
        errors = check(out["lines"])
        if not errors:
            break
        on_stage("Claude đang sửa %d lỗi lời đọc (lần %d)…" % (len(errors), rnd))
        messages = messages + [
            {"role": "assistant", "content": json.dumps(out, ensure_ascii=False)},
            {"role": "user", "content": "Lời đọc còn các lỗi sau. Trả lại TOÀN BỘ bản đã sửa, giữ nguyên những gì "
                                        "không lỗi:\n- " + "\n- ".join(errors[:40])},
        ]
        out = _clean(claude.structured(messages, sys_prompt, schema, provider, api_key, purpose=purpose + " (sửa lỗi)"))
    return out


def write(ask, kind_guide, provider, api_key=None, check=lambda lines: [], on_stage=lambda m: None):
    """Bước 1: {title, plan, lines}. ask: yêu cầu của người dùng + thời lượng + số dòng mong muốn."""
    sys_prompt = system(kind_guide)
    messages = [{"role": "user", "content": ask + "\n\nBước này CHỈ viết lời: `plan` là dàn ý ngắn (nhân vật muốn gì, "
                                                  "trở ngại, cú lật, kết), `lines` là lời đọc, mỗi phần tử một dòng."}]
    on_stage("Claude đang viết lời kể…")
    out = _clean(claude.structured(messages, sys_prompt, STORY_SCHEMA, provider, api_key, purpose="Viết lời kể"))
    return _repair(messages, out, sys_prompt, STORY_SCHEMA, provider, api_key, check, on_stage, "Viết lời kể")


def edit(draft, ask, kind_guide, provider, api_key=None, check=lambda lines: [], on_stage=lambda m: None):
    """Bước 2: biên tập viên đọc lại bản nháp, liệt kê vấn đề rồi viết lại. Trả về {title, lines, problems}."""
    sys_prompt = system(kind_guide, editor=True)
    listing = "\n".join("%d. %s" % (i + 1, x) for i, x in enumerate(draft["lines"]))
    messages = [{"role": "user", "content": "Yêu cầu gốc:\n%s\n\nBản nháp \"%s\" (dàn ý: %s):\n%s\n\nĐọc to bản nháp "
                                            "như người xem lần đầu, làm đúng các bước biên tập rồi trả lại bản đã sửa."
                 % (ask, draft["title"], draft.get("plan", ""), listing)}]
    on_stage("Claude đang biên tập lại lời kể cho liền mạch…")
    out = _clean(claude.structured(messages, sys_prompt, EDIT_SCHEMA, provider, api_key, purpose="Biên tập lời kể"))
    if not out["lines"]:                       # biên tập hỏng: giữ bản nháp
        return dict(draft, problems=[])
    return _repair(messages, out, sys_prompt, EDIT_SCHEMA, provider, api_key, check, on_stage, "Biên tập lời kể")


def compose(ask, kind_guide, provider, api_key=None, check=lambda lines: [], on_stage=lambda m: None):
    """write() rồi edit(): lời kể đã biên tập {title, lines, problems, plan}."""
    draft = write(ask, kind_guide, provider, api_key, check, on_stage)
    final = edit(draft, ask, kind_guide, provider, api_key, check, on_stage)
    return dict(final, plan=draft.get("plan", ""))


def feedback_block(previous_lines, feedback):
    """Đoạn thêm vào yêu cầu viết lời khi người dùng muốn viết lại bản trước theo góp ý."""
    if not (previous_lines and feedback and feedback.strip()):
        return ""
    old = "\n".join("%d. %s" % (k + 1, x) for k, x in enumerate(previous_lines))
    return ("\n\nĐây là lời kể bản trước (người dùng có thể đã tự sửa vài câu — giữ những câu họ sửa nếu góp ý "
            "không nói khác):\n%s\n\nNgười dùng muốn sửa: %s\nViết lại theo góp ý." % (old, feedback.strip()))


def note_block(note):
    """Đoạn thêm vào yêu cầu thiết kế hình khi người dùng góp ý cho phần hình."""
    note = (note or "").strip()
    return ("\n\nNgười dùng góp ý cho phần hình (làm theo, lời vẫn giữ nguyên): %s" % note) if note else ""


# ----------------------------------------------------------------- chuẩn LỜI chung cho mọi loại video
# Cụm "giọng AI" hay gặp trong lời đọc tiếng Việt (rút từ danh mục vn-humanize, MIT): (mẫu, cách sửa)
AI_TELLS = [
    (r"không chỉ\b.*\bmà còn", "bỏ “không chỉ… mà còn”, nói thẳng ý chính"),
    (r"không đơn thuần là", "nói thẳng điều đó là gì"),
    (r"\b(hãy cùng|cùng khám phá|cùng tìm hiểu)\b", "bỏ câu dẫn, vào thẳng nội dung"),
    (r"\bbạn có biết\b", "bỏ câu dẫn, nói luôn điều bất ngờ"),
    (r"\b(không thể phủ nhận|có thể nói rằng|suy cho cùng|xét cho cùng|về bản chất)\b", "bỏ cụm dẫn/châm ngôn"),
    (r"(^|[.!?…]\s*)(điều này|nó)\b", "dùng chủ ngữ cụ thể (người, vật) thay cho “điều này/nó”"),
    (r"\bmột cách\b", "bỏ “một cách”, dùng thẳng động từ/tính từ"),
    (r"(^|[.!?…,]\s*)(việc|sự)\s", "đừng danh từ hoá bằng “việc/sự”, nói bằng động từ"),
    (r"\b(đóng vai trò|chìa khoá|chìa khóa|hành trình|kỷ nguyên|nâng tầm|đột phá|mạnh mẽ|toàn diện|"
     r"lan toả|lan tỏa|mở ra cánh cửa|tuyệt vời|tối ưu|tiến hành|triển khai|thực hiện)\b",
     "từ sáo/văn công văn, thay bằng từ nói thường"),
    (r"\b(kết quả|bí quyết|sự thật|vấn đề là)\s*[:?]", "bỏ kiểu lật bài bằng dấu hai chấm/tự hỏi tự trả lời"),
]
# Tên nền tảng không được nói thẳng trên TikTok (anh Khánh dặn): gọi bằng biệt danh quen của dân mạng.
# (mẫu, biệt danh); kiểm cả lời đọc lẫn chữ trên hình
PLATFORM_NICKNAMES = [
    (r"tik\s*tok\s*shop|tiktokshop|tóp tóp shop", "sàn đen"),
    (r"shopee|sô\s*pi", "sàn cam"),
    (r"facebook|face\s*book|phây\s*(búc|búk)|\bfb\b", "phở bò"),
    (r"zalo|da\s*lô", "dép lào"),
    (r"youtube|you\s*tube|du\s*túp|\byt\b", "diu tút"),
]
# Kết bỏ lửng: video dừng ngay sau câu cuối nên câu cuối phải trọn vẹn
OPEN_ENDING = re.compile(r"(\.\.\.|…|\b(thế là|và|rồi|nhưng|thì|mà|nên|để)\s*[.!]?)\s*$", re.IGNORECASE)
HOOK_MAX = 16                    # câu móc đọc xong trong ~3 giây


# dấu câu làm giọng máy đọc sai / ngắt sai (anh Khánh nghe video 35a4fc53ec, 11/2026): (mẫu, cách sửa)
_NUM_WORD = r"(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)"
SPEECH_TRAPS = [
    (r"(?i)(?<!\w)%s\s*,\s*%s\s+(?:ngày|tháng|năm|tuần|giờ|phút|giây|lần|cái|người|hôm)(?!\w)"
     % (_NUM_WORD, _NUM_WORD),
     "số ước lượng có dấu phẩy (\"Một, hai ngày\") bị giọng ngắt như đang đếm từng số; viết liền \"Một hai ngày\""),
]


def speech_errors(texts, unit="Dòng"):
    """Dấu câu dễ làm giọng đọc sai (SPEECH_TRAPS), dùng chung khi viết lời mọi loại video."""
    errors = []
    for i, text in enumerate(texts, 1):
        voice = unicodedata.normalize("NFC", text or "")
        for pat, fix in SPEECH_TRAPS:
            m = re.search(pat, voice)
            if m:
                errors.append("%s %d (“%s”): %s." % (unit, i, voice.strip(), fix))
    return errors


def platform_errors(texts, unit="Dòng"):
    """Dòng nhắc thẳng tên Shopee / TikTok Shop / Facebook / Zalo / YouTube: phải đổi sang biệt danh."""
    errors = []
    for i, text in enumerate(texts, 1):
        voice = unicodedata.normalize("NFC", text or "")
        for pat, nick in PLATFORM_NICKNAMES:
            m = re.search(pat, voice, re.IGNORECASE)
            if m:
                errors.append("%s %d: không nhắc thẳng tên nền tảng “%s”, gọi là “%s”."
                              % (unit, i, m.group(0), nick))
                voice = voice[:m.start()] + voice[m.end():]
    return errors


def lint(lines, unit="Dòng", hook_max=HOOK_MAX):
    """Chuẩn lời chung (rút từ video vẽ tay, áp cho mọi loại): không giọng máy, câu móc ngắn, câu kết trọn vẹn.
    unit: tên một dòng trong thông báo lỗi ("Cảnh", "Dòng")."""
    errors = []
    if not lines:
        return errors
    for i, line in enumerate(lines, 1):
        voice = unicodedata.normalize("NFC", line)
        for pat, fix in AI_TELLS:
            m = re.search(pat, voice, re.IGNORECASE)
            if m:
                errors.append("%s %d: lời đọc nghe như máy viết (“%s”): %s. Viết lại câu cho tự nhiên."
                              % (unit, i, m.group(0).strip(" .,!?…"), fix))
    errors += platform_errors(lines, unit)
    errors += speech_errors(lines, unit)
    first = re.split(r"(?<=[.!?…:])\s+", lines[0].strip())[0]
    n = len(first.split())
    if n > hook_max:
        errors.append("%s 1 (câu móc): câu đầu %d tiếng là quá dài, câu móc phải đọc xong trong 3 giây "
                      "(tối đa %d tiếng); lời hứa để thành câu sau." % (unit, n, hook_max))
    last = lines[-1].strip()
    if OPEN_ENDING.search(last):
        errors.append("%s cuối: câu kết đang bỏ lửng (“%s”). Video dừng ngay sau câu này, nên câu cuối phải "
                      "trọn vẹn và trả lời hết điều câu móc đã hứa; muốn loop thì nhắc lại hình ảnh/con số của câu móc."
                      % (unit, last[-40:]))
    return errors
