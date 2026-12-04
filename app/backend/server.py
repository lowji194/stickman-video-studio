# -*- coding: utf-8 -*-
"""
Máy chủ cục bộ của app tạo video
================================
FastAPI phục vụ giao diện web (frontend/dist) và API:
  core/   phần dùng chung (dự án, cấu hình, giọng đọc, gọi Claude, tiến độ qua Server-Sent Events)
  kinds/  từng loại video, mỗi loại một router (hiện có: vẽ tay)

Chạy:  python server.py   (mở http://127.0.0.1:8765)
"""
import multiprocessing as mp
import os
import threading
import webbrowser

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import kinds
from core import api as core_api
from core import script, sfx_store
from core import store

DIST = os.path.join(store.APP_DIR, "frontend", "dist")
PORT = int(os.environ.get("VIDEO_APP_PORT", "8765"))

app = FastAPI(title="Video vẽ tay")
app.include_router(core_api.router)
app.include_router(sfx_store.router)
app.include_router(script.router)
from kinds.cartoon.api import router as cartoon_router
app.include_router(cartoon_router)
for _kind in kinds.KINDS.values():
    app.include_router(_kind["router"])

if os.path.isdir(DIST):
    app.mount("/", StaticFiles(directory=DIST, html=True), name="ui")


if __name__ == "__main__":
    mp.freeze_support()
    os.makedirs(store.PROJECTS, exist_ok=True)
    core_api.recover()
    # bộ tiếng hiệu ứng không nằm trong repo: tải nền những tiếng còn thiếu (lần đầu ~1 phút, cần mạng)
    threading.Thread(target=sfx_store.sfx_lib.fetch_all, daemon=True).start()
    url = "http://127.0.0.1:%d" % PORT
    print("App tạo video đang chạy tại", url)
    if not os.environ.get("VIDEO_APP_NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
