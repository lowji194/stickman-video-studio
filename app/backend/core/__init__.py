# -*- coding: utf-8 -*-
"""
Phần lõi dùng chung cho mọi loại video
=====================================
  store     lưu dự án (project.json), khoá ghi, việc nền, nhận file tải lên
  settings  config.json: cách gọi Claude, khoá và lựa chọn giọng đọc
  claude    gọi Claude (API key hoặc Claude Code CLI) trả JSON theo schema, tra cứu web
  api       API chung: cấu hình, đọc thử giọng, danh sách / tệp / tiến độ dự án, loại video

Mỗi loại video là một gói trong kinds/ (xem kinds/__init__.py).
"""
