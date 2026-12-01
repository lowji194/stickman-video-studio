# -*- coding: utf-8 -*-
"""Lưu dự án: mỗi dự án một thư mục data/projects/<id>/ với project.json và các tệp sinh ra."""
import json
import os
import threading
import time
import uuid
from urllib.parse import unquote

from fastapi import HTTPException

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(BACKEND)
DATA = os.environ.get("VIDEO_APP_DATA", os.path.join(APP_DIR, "data"))
PROJECTS = os.path.join(DATA, "projects")
UPLOADS = os.path.join(DATA, "uploads")

lock = threading.RLock()
versions = {}               # id dự án -> số phiên bản, tăng mỗi lần trạng thái đổi (SSE theo dõi)
cancels = {}                # id dự án -> Event huỷ việc đang chạy (render)


def pdir(pid):
    if not pid.replace("-", "").isalnum():
        raise HTTPException(404)
    return os.path.join(PROJECTS, pid)


def load(pid):
    path = os.path.join(pdir(pid), "project.json")
    # đọc trong khoá: trên Windows, file đang mở để đọc sẽ chặn os.replace của luồng ghi
    with lock:
        if not os.path.exists(path):
            raise HTTPException(404, "Không tìm thấy dự án")
        with open(path, encoding="utf-8") as f:
            return json.load(f)


def save(p):
    with lock:
        p["updated"] = time.time()
        d = pdir(p["id"])
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, "project.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=1)
        # trình diệt virus / chỉ mục tìm kiếm của Windows đôi khi giữ file một lúc: thử lại ngắn
        for attempt in range(20):
            try:
                os.replace(tmp, os.path.join(d, "project.json"))
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05)
        versions[p["id"]] = versions.get(p["id"], 0) + 1


def update(pid, fn):
    """Đọc-sửa-ghi có khoá: mọi luồng nền cập nhật dự án qua hàm này."""
    with lock:
        p = load(pid)
        before = p.get("status")
        fn(p)
        if p.get("status") in BUSY and p.get("status") != before:
            p["busy_since"] = time.time()          # giao diện tính "đã chờ bao lâu" từ mốc này
        save(p)
        return p


def new_id():
    return uuid.uuid4().hex[:10]


def all_ids():
    return os.listdir(PROJECTS) if os.path.isdir(PROJECTS) else []


def spawn(target, *args):
    threading.Thread(target=target, args=args, daemon=True).start()


BUSY = ("drafting", "rendering")


def ensure_idle(p):
    if p["status"] in BUSY:
        raise HTTPException(409, "Dự án đang bận")


# ----------------------------------------------------------------- tệp tải lên
MAX_UPLOAD = 300 * 1024 * 1024
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


async def receive(request, folder, allowed):
    """Nhận file gửi thẳng trong body (tên ở header X-Filename) — không cần thư viện multipart."""
    name = unquote(os.path.basename(request.headers.get("x-filename", "")).strip())
    ext = os.path.splitext(name)[1].lower()
    if ext not in allowed:
        raise HTTPException(400, "Định dạng %s chưa hỗ trợ (dùng %s)" % (ext or "này", ", ".join(sorted(allowed))))
    data = await request.body()
    if not data:
        raise HTTPException(400, "File rỗng")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File quá lớn (tối đa 300 MB)")
    os.makedirs(folder, exist_ok=True)
    stored = "%s%s" % (uuid.uuid4().hex[:12], ext)
    with open(os.path.join(folder, stored), "wb") as f:
        f.write(data)
    return stored, name
