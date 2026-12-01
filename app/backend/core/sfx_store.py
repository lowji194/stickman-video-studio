# -*- coding: utf-8 -*-
"""
Hiệu ứng âm thanh dùng chung cho mọi loại video
===============================================
Thư viện tiếng có sẵn (skill/assets/sfx, skill/scripts/sfx.py) + tiếng riêng của từng dự án
(<dự án>/sfx/my_*.mp3 + index.json): tải từ myinstants, người dùng tải lên, hoặc app tự tải khi Claude
yêu cầu ("sfx_search"). API: /api/sfx..., /api/projects/{pid}/sfx...
"""
import json
import os
import re
import sys
import unicodedata

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import store

SKILL_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), "skill", "scripts")
if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)
import sfx as sfx_lib  # noqa: E402
import sfx_fetch  # noqa: E402

router = APIRouter()


def sfx_dir(pid):
    return os.path.join(store.pdir(pid), "sfx")


def index(pid):
    try:
        with open(os.path.join(sfx_dir(pid), "index.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save_index(pid, items):
    d = sfx_dir(pid)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "index.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(d, "index.json"))


def new_id(pid, label):
    base = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:28] or "tieng"
    taken = {it["id"] for it in index(pid)}
    sid, k = sfx_lib.CUSTOM_PREFIX + base, 2
    while sid in taken:
        sid, k = "%s%s_%d" % (sfx_lib.CUSTOM_PREFIX, base, k), k + 1
    return sid


def known_ids(pid):
    """Id tiếng dùng được trong dự án: thư viện chung + tiếng riêng."""
    return set(sfx_lib.catalog()) | {it["id"] for it in index(pid)}


def fetch(pid, items, stage=lambda msg: None):
    """Tiếng Claude yêu cầu tìm ("sfx_search") mà thư viện không có: tự tìm trên myinstants, tải kết quả khớp
    nhất về dự án và gắn id vào "sfx" của mục đó. Cùng truy vấn thì dùng lại tiếng đã tải.
    items: các dict (phần tử / câu) có thể mang "sfx_search"."""
    todo = [el for el in items if el.get("sfx_search")]
    for el in items:                          # "" = không cần tìm
        if "sfx_search" in el and not el["sfx_search"]:
            el.pop("sfx_search")
    if not todo:
        return
    stage("Đang tải hiệu ứng âm thanh…")
    idx = index(pid)
    by_q = {it["query"]: it["id"] for it in idx if it.get("query")}
    for el in todo:
        q = " ".join(str(el.pop("sfx_search")).split())[:60]
        if el.get("sfx"):
            continue
        sid = by_q.get(q.lower())
        if not sid:
            try:
                sid = new_id(pid, q)
                h, r = sfx_fetch.auto_download(q, os.path.join(sfx_dir(pid), sid + ".mp3"))
            except sfx_fetch.FetchError as exc:
                print("không tải được tiếng", q, exc)
                el.pop("sfx_at", None)
                continue
            idx.append({"id": sid, "label": h["name"][:60], "duration": r["duration"], "source": h["url"],
                        "query": q.lower(), "auto": True})
            save_index(pid, idx)
            by_q[q.lower()] = sid
        el["sfx"] = sid


# ----------------------------------------------------------------- API
class SfxAdd(BaseModel):
    url: str
    label: str


@router.get("/api/sfx")
def sfx_library():
    """Bộ tiếng có sẵn (skill/assets/sfx/catalog.json)."""
    return {"items": [dict(it, url="/api/sfx/file/" + it["id"]) for it in sfx_lib.catalog().values()]}


@router.get("/api/sfx/file/{sid}")
def sfx_file(sid: str):
    path = sfx_lib.resolve(sid) if sid in sfx_lib.catalog() else None
    if not path:
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


@router.get("/api/sfx/search")
def sfx_search(q: str, page: int = 1):
    """Tìm trên myinstants.com (kết quả để nghe thử và tải về dự án)."""
    q = q.strip()[:80]
    if not q:
        return {"items": []}
    try:
        return {"items": sfx_fetch.search(q, max(1, min(page, 20)))}
    except sfx_fetch.FetchError as exc:
        raise HTTPException(502, "Không tìm được trên myinstants: %s" % exc)


@router.get("/api/projects/{pid}/sfx")
def project_sfx(pid: str):
    store.load(pid)
    return {"items": [dict(it, url="/api/projects/%s/file/sfx/%s.mp3" % (pid, it["id"])) for it in index(pid)]}


@router.post("/api/projects/{pid}/sfx")
def add_project_sfx(pid: str, body: SfxAdd):
    """Tải một tiếng từ myinstants về dùng riêng cho dự án này."""
    store.load(pid)
    label = body.label.strip()[:60] or "Tiếng tải về"
    sid = new_id(pid, label)
    try:
        r = sfx_fetch.download(body.url, os.path.join(sfx_dir(pid), sid + ".mp3"))
    except sfx_fetch.FetchError as exc:
        raise HTTPException(400, str(exc))
    item = {"id": sid, "label": label, "duration": r["duration"], "source": body.url}
    save_index(pid, index(pid) + [item])
    return dict(item, url="/api/projects/%s/file/sfx/%s.mp3" % (pid, sid))


@router.post("/api/projects/{pid}/sfx/upload")
async def upload_project_sfx(pid: str, request: Request):
    """Tiếng của người dùng (file trên máy) cho dự án này; chuẩn hoá như tiếng tải về."""
    store.load(pid)
    d = sfx_dir(pid)
    stored, name = await store.receive(request, d, store.AUDIO_EXT)
    src = os.path.join(d, stored)
    label = os.path.splitext(name)[0][:60] or "Tiếng của tôi"
    sid = new_id(pid, label)
    try:
        dur = sfx_fetch.normalize(src, os.path.join(d, sid + ".mp3"))
    except sfx_fetch.FetchError as exc:
        raise HTTPException(400, str(exc))
    finally:
        try:
            os.remove(src)
        except OSError:
            pass
    item = {"id": sid, "label": label, "duration": dur, "source": "upload"}
    save_index(pid, index(pid) + [item])
    return dict(item, url="/api/projects/%s/file/sfx/%s.mp3" % (pid, sid))


@router.delete("/api/projects/{pid}/sfx/{sid}")
def delete_project_sfx(pid: str, sid: str):
    store.load(pid)
    items = index(pid)
    if not any(it["id"] == sid for it in items):
        raise HTTPException(404)
    save_index(pid, [it for it in items if it["id"] != sid])
    try:
        os.remove(os.path.join(sfx_dir(pid), sid + ".mp3"))
    except OSError:
        pass
    return {"ok": True}
