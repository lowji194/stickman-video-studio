# -*- coding: utf-8 -*-
"""API chung cho mọi loại video: cấu hình, đọc thử giọng, danh sách / tệp / tiến độ dự án, loại video."""
import asyncio
import json
import os
import shutil
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

import tts
from . import claude, store
from .settings import TtsChoice, read_config, tts_cfg, write_config

router = APIRouter()
TTS_TEST_DIR = os.path.join(store.DATA, "tts-test")


class ClaudeSettings(BaseModel):
    api_key: str | None = None
    provider: str | None = None
    model: str | None = None


class ProviderValues(BaseModel):
    values: dict


class TtsTest(BaseModel):
    provider: str
    voice: str
    speed: float = 1.0
    values: dict | None = None
    text: str | None = None


class LexiconText(BaseModel):
    text: str = ""


def _hint(v):
    return ("…" + v[-4:]) if v else None


def _tts_configured(meta, values):
    return all(values.get(f["key"]) for f in meta["fields"] if f.get("required"))


def _merge_values(provider_id, values, cfg=None):
    """Gộp giá trị người dùng gửi với giá trị đã lưu: trường mật khẩu để trống = giữ key cũ."""
    saved = tts_cfg(provider_id, cfg)
    meta = next((m for m in tts.PROVIDERS if m["id"] == provider_id), None)
    if meta is None:
        raise HTTPException(404, "Không có nhà cung cấp giọng đọc này")
    out = dict(saved)
    for f in meta["fields"]:
        v = (values or {}).get(f["key"])
        if v is None:
            continue
        v = str(v).strip()
        if f["type"] == "password" and not v:
            continue
        out[f["key"]] = v
    return out


# ----------------------------------------------------------------- loại video
@router.get("/api/kinds")
def list_kinds():
    import kinds
    return [{k: v for k, v in m.items() if isinstance(v, (str, int, float, bool))} for m in kinds.KINDS.values()]


# ----------------------------------------------------------------- cấu hình
@router.get("/api/config")
def get_config():
    cfg = read_config()
    c = cfg["claude"]
    providers = []
    for m in tts.PROVIDERS:
        vals = tts_cfg(m["id"], cfg)
        secret_keys = [f["key"] for f in m["fields"] if f["type"] == "password"]
        providers.append(dict(
            m,
            configured=_tts_configured(m, vals),
            values={k: v for k, v in vals.items() if k not in secret_keys},
            secrets={k: _hint(vals.get(k)) for k in secret_keys},
        ))
    return {"claude": {"provider": c.get("provider", "auto"), "model": claude.model_id(), "models": claude.MODELS,
                       "available": claude.available_providers(c.get("api_key") or None),
                       "api_key_set": bool(c.get("api_key")), "api_key_hint": _hint(c.get("api_key"))},
            "tts": {"default": cfg["tts"]["default"], "providers": providers,
                    "lexicon": tts.pronounce.format_lexicon(cfg["tts"].get("lexicon"))}}


@router.put("/api/config/claude")
def put_claude(body: ClaudeSettings):
    cfg = read_config()
    if body.api_key is not None and body.api_key.strip():
        cfg["claude"]["api_key"] = body.api_key.strip()
    if body.provider is not None:
        cfg["claude"]["provider"] = body.provider
    if body.model is not None:
        if not claude.price_of(body.model):
            raise HTTPException(400, "Không có model này")
        cfg["claude"]["model"] = body.model
    write_config(cfg)
    return get_config()


@router.put("/api/config/tts/{provider_id}")
def put_tts_provider(provider_id: str, body: ProviderValues):
    cfg = read_config()
    cfg["tts"]["providers"][provider_id] = _merge_values(provider_id, body.values, cfg)
    write_config(cfg)
    return get_config()


@router.put("/api/config/tts-default")
def put_tts_default(body: TtsChoice):
    cfg = read_config()
    cfg["tts"]["default"] = body.model_dump()
    write_config(cfg)
    return get_config()


@router.put("/api/config/tts-lexicon")
def put_tts_lexicon(body: LexiconText):
    cfg = read_config()
    cfg["tts"]["lexicon"] = tts.pronounce.parse_lexicon(body.text)
    write_config(cfg)
    return get_config()


@router.post("/api/tts/pronounce")
def tts_pronounce(body: LexiconText):
    """Lời sẽ thực sự gửi sang giọng đọc (sau khi phiên âm) — để xem trước ở trang Cài đặt."""
    return {"spoken": tts.pronounce.spoken(body.text, read_config()["tts"].get("lexicon"))[0]}


@router.post("/api/tts/test")
def tts_test(body: TtsTest):
    values = dict(_merge_values(body.provider, body.values or {}), lexicon=read_config()["tts"].get("lexicon") or {})
    try:
        r = tts.test(body.provider, values, body.voice, body.text)
    except Exception as exc:                                         # noqa: BLE001
        raise HTTPException(502, str(exc))
    os.makedirs(TTS_TEST_DIR, exist_ok=True)
    name = "%s-%s.mp3" % (body.provider, uuid.uuid4().hex[:8])
    shutil.copyfile(r["audio_path"], os.path.join(TTS_TEST_DIR, name))
    return {"url": "/api/tts/file/" + name, "duration": r.get("duration", 0)}


@router.get("/api/tts/file/{name}")
def tts_file(name: str):
    full = os.path.join(TTS_TEST_DIR, os.path.basename(name))
    if not os.path.isfile(full):
        raise HTTPException(404)
    return FileResponse(full, media_type="audio/mpeg")


# ----------------------------------------------------------------- dự án (mọi loại)
@router.get("/api/projects")
def list_projects():
    import kinds
    out = []
    for pid in store.all_ids():
        try:
            p = store.load(pid)
        except HTTPException:
            continue
        item = {k: p.get(k) for k in ("id", "title", "prompt", "status", "created", "updated", "thumbs_version")}
        kind = kinds.kind_of(p)
        item["kind"] = kind["id"]
        item["shots"] = len((p.get("storyboard") or {}).get("shots", []))
        item["thumb"] = kind["card_thumb"](p)          # ảnh thẻ 9:16 ở trang chủ, None nếu chưa có
        out.append(item)
    return sorted(out, key=lambda p: p["updated"] or 0, reverse=True)


@router.post("/api/uploads")
async def upload(request: Request):
    """Tệp dùng khi tạo dự án (phụ đề, ghi âm…): trả id để gửi kèm yêu cầu tạo."""
    stored, name = await store.receive(request, store.UPLOADS, store.AUDIO_EXT | {".srt"})
    return {"id": stored, "name": name}


@router.get("/api/projects/{pid}")
def get_project(pid: str):
    return store.load(pid)


@router.delete("/api/projects/{pid}")
def delete_project(pid: str):
    store.load(pid)
    shutil.rmtree(store.pdir(pid), ignore_errors=True)
    return {"ok": True}


@router.post("/api/projects/{pid}/cancel")
def cancel_job(pid: str):
    ev = store.cancels.get(pid)
    if ev is not None:
        ev.set()
    return {"ok": True}


@router.get("/api/projects/{pid}/file/{path:path}")
def project_file(pid: str, path: str):
    base = os.path.realpath(store.pdir(pid))
    full = os.path.realpath(os.path.join(base, path))
    if not full.startswith(base + os.sep) or not os.path.isfile(full):
        raise HTTPException(404)
    return FileResponse(full, headers={"Cache-Control": "no-store"})


@router.get("/api/projects/{pid}/events")
async def events(pid: str):
    store.load(pid)

    async def gen():
        seen = -1
        while True:
            v = store.versions.get(pid, 0)
            if v != seen:
                seen = v
                try:
                    yield "data: %s\n\n" % json.dumps(store.load(pid), ensure_ascii=False)
                except HTTPException:
                    return
            else:
                yield ": ping\n\n"
            await asyncio.sleep(0.3)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def recover():
    """Khởi động lại app giữa chừng: việc nền đã mất, trả dự án về trạng thái làm tiếp được."""
    for pid in store.all_ids():
        try:
            p = store.load(pid)
        except HTTPException:
            continue
        if p["status"] == "drafting":
            from . import script
            fix = script.recover(p)
            store.update(pid, lambda q: q.update(fix))
        elif p["status"] == "rendering":
            store.update(pid, lambda q: q.update(status="storyboard",
                                                 render=dict(q.get("render") or {}, state="cancelled")))
