# -*- coding: utf-8 -*-
"""Quy tắc hình ảnh chung (core/prompts/visual_rules.md) gắn vào prompt dựng hình của mọi loại video — cùng một
chuẩn với .claude/skills/chuan-hinh-anh/SKILL.md, để kịch bản sau này không chọn / đặt hình thô."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def rules():
    with open(os.path.join(HERE, "prompts", "visual_rules.md"), encoding="utf-8") as f:
        return f.read().strip()
