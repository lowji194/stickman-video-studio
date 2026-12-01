# -*- coding: utf-8 -*-
"""
Dựng từng cảnh song song, dùng lại cảnh đã dựng, tự thử lại cảnh lỗi (dùng chung cho mọi loại video)
====================================================================================================
  signature(...)   "chữ ký" của một clip: nội dung cảnh + mã engine (thời gian sửa các file .py). Clip có chữ ký
                   trùng (tệp <clip>.sig) là dùng lại được: bấm Dựng lại chỉ dựng cảnh đã sửa hoặc cảnh lỗi.
  fresh / mark / unmark   đọc / ghi / xoá chữ ký cạnh clip.
  run_pool(...)    chạy worker cho các cảnh trong process con, báo sự kiện; cảnh lỗi được chạy lại RETRIES lần
                   (lỗi thoáng qua như file đang bị khoá trên Windows) trước khi báo lỗi.
"""
import glob
import hashlib
import json
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor

RETRIES = 1


def code_version(*dirs):
    """Thời gian sửa mới nhất của mã engine: sửa engine thì mọi clip cũ tự hết hạn."""
    times = [os.path.getmtime(f) for d in dirs for f in glob.glob(os.path.join(d, "*.py"))]
    return round(max(times), 3) if times else 0


def signature(*parts):
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def fresh(clip, sig):
    try:
        with open(clip + ".sig", encoding="utf-8") as f:
            return os.path.isfile(clip) and f.read().strip() == sig
    except OSError:
        return False


def mark(clip, sig):
    with open(clip + ".sig", "w", encoding="utf-8") as f:
        f.write(sig)


def unmark(clip):
    try:
        os.remove(clip + ".sig")
    except OSError:
        pass


def run_pool(indices, submit, on_event, cancel_event, workers, key="shot"):
    """Chạy submit(pool, i, queue, ev) cho từng i, đọc sự kiện {key: i, "kind": …} và gọi on_event(e).
    Cảnh lỗi chạy lại tối đa RETRIES lần (on_event nhận {"kind": "retry"}). Trả về (lỗi {i: message}, đã huỷ?)."""
    ctx = mp.get_context("spawn")
    errors = {}
    todo = list(indices)
    with ctx.Manager() as mgr:
        queue, ev = mgr.Queue(), mgr.Event()
        cancel_event(ev)
        for attempt in range(RETRIES + 1):
            if not todo or ev.is_set():
                break
            if attempt:
                for i in todo:
                    on_event({key: i, "kind": "retry", "attempt": attempt})
            failed = {}
            with ProcessPoolExecutor(max_workers=max(1, min(workers, len(todo))), mp_context=ctx) as pool:
                futs = [submit(pool, i, queue, ev) for i in todo]
                remaining = len(todo)
                while remaining:
                    try:
                        e = queue.get(timeout=0.5)
                    except Exception:                                # noqa: BLE001
                        if all(f.done() for f in futs) and queue.empty():
                            break
                        continue
                    if e["kind"] == "error":
                        failed[e[key]] = e["message"]
                    if e["kind"] in ("done", "error", "cancelled"):
                        remaining -= 1
                    if e["kind"] != "error" or attempt == RETRIES:
                        on_event(e)
                # process con chết hẳn (không kịp báo lỗi): coi như lỗi
                for i, f in zip(todo, futs):
                    exc = f.exception() if f.done() and not f.cancelled() else None
                    if exc is not None and i not in failed:
                        failed[i] = "%s: %s" % (type(exc).__name__, exc)
                        if attempt == RETRIES:
                            on_event({key: i, "kind": "error", "message": failed[i]})
            errors, todo = failed, sorted(failed)
        cancelled = ev.is_set()
    return errors, cancelled
