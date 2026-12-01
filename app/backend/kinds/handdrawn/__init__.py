# -*- coding: utf-8 -*-
"""
Loại video "Vẽ tay"
==================
Người que vẽ từng nét trên giấy, giọng đọc tiếng Việt, phụ đề karaoke; video 4:5 kèm ảnh bìa 9:16.
  api.py         API riêng (tạo dự án, kịch bản, âm thanh, cài đặt, dựng)
  storyboard.py  Claude viết kịch bản + phân cảnh, kiểm tra bằng engine vẽ
  engine.py      cầu nối tới engine vẽ trong skill/scripts (Pillow, 60 fps, render song song)
  importer.py    tạo dự án từ phụ đề SRT (+ ghi âm riêng)
  finish.py      khâu hoàn thiện bằng HyperFrames (app/finisher)
  prompts/       prompt hệ thống của Claude
"""
from . import api

KIND = {
    "id": api.KIND_ID,
    "label": "Vẽ tay",
    "description": "Người que vẽ từng nét, giọng đọc và phụ đề karaoke",
    "router": api.router,
    "card_thumb": api.card_thumb,
}
