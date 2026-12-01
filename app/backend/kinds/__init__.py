# -*- coding: utf-8 -*-
"""
Các loại video
==============
Mỗi loại là một gói con, khai báo KIND:
  {"id", "label", "description",          hiện ở trang chủ khi chọn loại video
   "router": APIRouter,                   API riêng của loại (tạo dự án, kịch bản, dựng…)
   "card_thumb": f(project) -> path|None} ảnh thẻ 9:16 trong thư mục dự án

Dự án lưu "kind"; dự án cũ không có trường này là loại mặc định (vẽ tay).
Thêm loại mới: tạo kinds/<id>/ với KIND rồi thêm vào KINDS bên dưới.
"""
from .handdrawn import KIND as HANDDRAWN

KINDS = {k["id"]: k for k in (HANDDRAWN,)}
DEFAULT = HANDDRAWN["id"]


def kind_of(p):
    return KINDS.get(p.get("kind") or DEFAULT, HANDDRAWN)
