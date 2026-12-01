# -*- coding: utf-8 -*-
"""
Luồng kịch bản hai bước (dùng chung cho mọi loại video)
======================================================
  ý tưởng ──► LỜI (chỉ chữ, rẻ) ──► người dùng sửa lời ──► HÌNH (thiết kế cho lời đã chốt; song song Claude phân
  tích cách đọc từ, core/pronounce_ai.py) ──► sửa từng / nhiều / cả
  hình bằng prompt ──► đọc giọng + dựng video (như cũ)

Trạng thái dự án:
  drafting    Claude đang làm; job = "write" (viết lời) | "design" (thiết kế hình cả video) | "edit" (sửa hình các câu
              job_indices); stage nói rõ đang ở bước nào; busy_since = lúc bắt đầu (store.update tự ghi)
  script      lời đã có (p["script"] = {title, lines, plan, edits}), chờ người dùng sửa / duyệt
  storyboard  đã có hình, chờ duyệt (như cũ)  →  rendering  →  done
  error       lỗi; còn p["script"] mà chưa có storyboard thì giao diện vẫn mở bước sửa lời

Mỗi loại video đăng ký một Flow (register) gồm các hàm của riêng nó; các đường dẫn API ở đây dùng chung.
"""
from dataclasses import dataclass
from typing import Callable
import threading
import traceback

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import claude, pronounce_ai, store
from .settings import provider_and_key

router = APIRouter()
MAX_LINES = 200
MAX_LINE_CHARS = 400


@dataclass
class Flow:
    # write(p, feedback, previous_lines, provider, key, stage) -> {title, lines, plan, problems}
    write: Callable
    # design(pid, p, lines, title, note, provider, key, stage) -> storyboard (đã vá, đã tải tiếng)
    design: Callable
    # edit_one(pid, i, instruction) -> None: sửa hình MỘT câu/cảnh bằng Claude, tự lưu vào dự án (không đổi
    # trạng thái, không kiểm tra dự án rảnh, không dựng ảnh phác — nơi gọi lo); lỗi báo bằng HTTPException
    edit_one: Callable
    # thumbs(pid, indices=None): dựng lại ảnh phác (None = tất cả)
    thumbs: Callable
    # lines_of(storyboard) -> lời từng câu/cảnh (dự án cũ chưa có p["script"])
    lines_of: Callable
    # count(storyboard) -> số câu/cảnh
    count: Callable
    # tên một đơn vị trong thông báo tiến độ: "cảnh" (vẽ tay) | "câu" (loại video mỗi câu một cảnh)
    unit: str = "câu"


FLOWS: dict[str, Flow] = {}


def register(kind_id, flow):
    FLOWS[kind_id] = flow


def _flow(p):
    import kinds
    f = FLOWS.get(kinds.kind_of(p)["id"])
    if f is None:
        raise HTTPException(400, "Loại video này chưa hỗ trợ bước sửa lời")
    return f


def _stage(pid):
    return lambda msg: store.update(pid, lambda q: q.update(stage=msg))


def _clean_lines(lines):
    out = [" ".join(str(x).split())[:MAX_LINE_CHARS] for x in lines or []]
    return [x for x in out if x][:MAX_LINES]


def script_of(p):
    """Lời hiện tại của dự án: p["script"], hoặc lấy từ storyboard với dự án làm trước khi có bước sửa lời."""
    if p.get("script") and p["script"].get("lines"):
        return p["script"]
    sb = p.get("storyboard") or {}
    lines = _flow(p).lines_of(sb) if sb else []
    return {"title": sb.get("title") or p.get("title", ""), "lines": lines, "plan": "", "edits": []}


# ----------------------------------------------------------------- việc nền
def write_job(pid, feedback=None):
    """Claude viết lời (hoặc viết lại theo góp ý). Xong -> trạng thái script."""
    stage = _stage(pid)
    try:
        p = store.load(pid)
        flow = _flow(p)
        previous = script_of(p)["lines"] if feedback else None
        provider, key = provider_and_key()
        with claude.track(pid, "Sửa lời theo góp ý" if feedback else "Viết lời"):
            told = flow.write(p, feedback, previous, provider, key, stage)
        script = {"title": told.get("title") or p["title"], "lines": _clean_lines(told["lines"]),
                  "plan": told.get("plan", ""), "edits": told.get("problems", [])}
        store.update(pid, lambda q: q.update(script=script, title=script["title"], status="script", stage=None,
                                             error=None))
    except Exception as exc:                                         # noqa: BLE001
        traceback.print_exc()
        msg = str(exc)
        store.update(pid, lambda q: q.update(status="error", stage=None, error=msg))


def design_job(pid, note=""):
    """Claude thiết kế hình cho lời đã chốt (cả video). Xong -> trạng thái storyboard."""
    stage = _stage(pid)
    try:
        p = store.load(pid)
        flow = _flow(p)
        script = script_of(p)
        provider, key = provider_and_key()
        # lời đã chốt: Claude phân tích cách đọc từ tiếng Anh / tên riêng song song với lúc thiết kế hình
        said = threading.Thread(target=pronounce_ai.ensure, args=(pid, script["lines"]), daemon=True)
        said.start()
        with claude.track(pid, "Thiết kế lại hình theo góp ý" if note else "Thiết kế hình"):
            board = flow.design(pid, p, script["lines"], script["title"], note, provider, key, stage)
        said.join()
        board["story"] = {"plan": script.get("plan", ""), "edits": script.get("edits", [])}
        stage("Đang dựng ảnh phác…")
        store.update(pid, lambda q: q.update(storyboard=board, render=None))
        flow.thumbs(pid)
        store.update(pid, lambda q: q.update(status="storyboard", stage=None, error=None))
    except Exception as exc:                                         # noqa: BLE001
        traceback.print_exc()
        msg = str(exc)
        # còn hình cũ thì quay về duyệt hình, không thì về bước sửa lời
        store.update(pid, lambda q: q.update(status="storyboard" if q.get("storyboard") else "error", stage=None,
                                             error=msg))


def edit_many_job(pid, indices, instruction):
    """Sửa hình nhiều câu/cảnh cùng một yêu cầu: lần lượt từng câu (mỗi câu giữ mạch với các câu còn lại)."""
    stage = _stage(pid)
    errors = []
    try:
        flow = _flow(store.load(pid))
        for n, i in enumerate(indices, 1):
            stage("Claude đang vẽ lại hình %s %d (%d/%d)…" % (flow.unit, i + 1, n, len(indices)))
            try:
                flow.edit_one(pid, i, instruction)
            except HTTPException as exc:
                errors.append("%s %d: %s" % (flow.unit.capitalize(), i + 1, exc.detail))
        stage("Đang dựng lại ảnh phác…")
        flow.thumbs(pid, indices)
    except Exception as exc:                                         # noqa: BLE001
        traceback.print_exc()
        errors.append(str(exc))
    finally:
        msg = "; ".join(errors) or None
        store.update(pid, lambda q: q.update(status="storyboard", stage=None, error=msg))


def _settled(p):
    """Trạng thái khi quay lại hình đang có: đã có video dựng từ hình này thì "done", không thì chờ duyệt."""
    r = p.get("render") or {}
    return "done" if r.get("video") or r.get("state") == "done" else "storyboard"


def ensure_designed(p):
    """Dựng video chỉ khi hình khớp lời: đang ở bước sửa lời (hình cũ có thể lệch lời mới) thì chặn."""
    if p["status"] == "script":
        raise HTTPException(400, "Lời đã đổi: hãy tạo hình cho lời mới trước khi dựng video")


def start(pid):
    """Gọi khi vừa tạo dự án: viết lời trước."""
    store.spawn(write_job, pid)


def recover(p):
    """App tắt giữa lúc Claude đang làm: trả về bước làm tiếp được."""
    if p.get("storyboard"):
        return {"status": "storyboard", "stage": None, "error": "App đã tắt khi Claude đang làm; hình cũ vẫn giữ."}
    if p.get("script"):
        return {"status": "script", "stage": None, "error": "App đã tắt khi đang thiết kế hình. Hãy bấm tạo hình lại."}
    return {"status": "error", "stage": None, "error": "App đã tắt khi đang viết kịch bản. Hãy viết lại."}


# ----------------------------------------------------------------- API
class ScriptIn(BaseModel):
    title: str
    lines: list[str]


class Feedback(BaseModel):
    feedback: str = ""


class Redesign(BaseModel):
    note: str = ""
    indices: list[int] = []      # rỗng = thiết kế lại cả video


def _busy(p):
    store.ensure_idle(p)


@router.put("/api/projects/{pid}/script")
def save_script(pid: str, body: ScriptIn):
    """Lưu lời người dùng sửa tay (chỉ ở bước sửa lời)."""
    p = store.load(pid)
    _busy(p)
    lines = _clean_lines(body.lines)
    if not lines:
        raise HTTPException(400, "Kịch bản cần ít nhất một câu")
    old = script_of(p)

    def apply(q):
        q["script"] = dict(old, title=" ".join(body.title.split()) or old["title"], lines=lines)
        q["title"] = q["script"]["title"]
        if q["status"] in ("error", "done", "storyboard"):
            q["status"] = "script"
        q["error"] = None
    store.update(pid, apply)
    return store.load(pid)


@router.post("/api/projects/{pid}/script/rewrite")
def rewrite_script(pid: str, body: Feedback):
    """Claude viết lại LỜI theo góp ý (chỉ chữ, không đụng tới hình)."""
    p = store.load(pid)
    _busy(p)
    _flow(p)
    store.update(pid, lambda q: q.update(status="drafting", job="write", stage="Đang chuẩn bị…", error=None))
    store.spawn(write_job, pid, body.feedback.strip() or "Viết lại cho hay hơn")
    return store.load(pid)


@router.post("/api/projects/{pid}/script/reopen")
def reopen_script(pid: str):
    """Từ bước duyệt hình quay lại sửa lời (hình cũ giữ tới khi tạo hình lại)."""
    p = store.load(pid)
    _busy(p)
    if p.get("source"):
        raise HTTPException(400, "Lời đọc lấy từ bản thu/phụ đề nên không sửa lời ở đây được")
    script = script_of(p)
    store.update(pid, lambda q: q.update(script=script, status="script", error=None))
    return store.load(pid)


@router.post("/api/projects/{pid}/script/keep")
def keep_storyboard(pid: str):
    """Bỏ các sửa lời, quay lại hình đang có (lời trở về đúng lời của hình)."""
    p = store.load(pid)
    _busy(p)
    sb = p.get("storyboard")
    if not sb:
        raise HTTPException(400, "Chưa có hình để quay lại")
    if p["status"] != "script":
        return p
    lines = _flow(p).lines_of(sb)
    store.update(pid, lambda q: q.update(script=dict(script_of(q), lines=lines), status=_settled(q), error=None))
    return store.load(pid)


@router.post("/api/projects/{pid}/design")
def design(pid: str, body: Redesign):
    """Thiết kế hình cho lời đã chốt (cả video), hoặc sửa hình theo góp ý: indices rỗng = cả video, có indices = chỉ
    các câu/cảnh đó."""
    p = store.load(pid)
    _busy(p)
    flow = _flow(p)
    note = body.note.strip()
    if body.indices:
        if not p.get("storyboard"):
            raise HTTPException(400, "Chưa có hình để sửa")
        n = flow.count(p["storyboard"])
        idx = sorted({i for i in body.indices if 0 <= i < n})
        if not idx:
            raise HTTPException(400, "Chưa chọn cảnh nào")
        if not note:
            raise HTTPException(400, "Hãy nhập yêu cầu sửa")
        store.update(pid, lambda q: q.update(status="drafting", job="edit", job_indices=idx, stage="Đang chuẩn bị…",
                                             error=None))
        store.spawn(edit_many_job, pid, idx, note)
        return store.load(pid)
    if not script_of(p)["lines"]:
        raise HTTPException(400, "Chưa có lời để thiết kế hình")
    store.update(pid, lambda q: q.update(status="drafting", job="design", stage="Đang chuẩn bị…", error=None))
    store.spawn(design_job, pid, note)
    return store.load(pid)
