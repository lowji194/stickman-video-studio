# -*- coding: utf-8 -*-
"""
API của loại "Video vẽ tay"
==========================
ý tưởng / phụ đề -> kịch bản (Claude) -> giọng đọc -> vẽ từng cảnh song song -> hoàn thiện (HyperFrames)
-> ghép + ảnh bìa. Đường dẫn API giữ nguyên như trước khi tách gói (/api/projects/...).
"""
import os
import threading
import time
import traceback

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core import claude, clips as clip_cache, pronounce_ai, script, sfx_store, store, story
from core.brand import asset_brand, brand_of
from core.settings import TtsChoice, project_tts, provider_and_key, tts_run_cfg
import tts
from . import engine, finish, importer, storyboard
import brands  # noqa: E402  (skill/scripts, engine đã thêm vào sys.path)

KIND_ID = "handdrawn"
router = APIRouter()
COVER = "thumbs/cover.jpg"


def full_spec(p, i):
    spec = engine.shot_spec(p, i)
    spec["tts"] = project_tts(p)
    # ảnh người dùng tải lên lưu đường dẫn tương đối trong thư mục dự án
    spec["elements"] = [dict(e, base_dir=store.pdir(p["id"])) if e.get("type") == "image" else e
                        for e in spec["elements"]]
    spec["sfx_dirs"] = [sfx_store.sfx_dir(p["id"])]       # tiếng riêng của dự án (my_...) đứng trước thư viện chung
    return spec


def card_thumb(p):
    """Ảnh thẻ 9:16 ở trang chủ: ảnh bìa, dự án cũ chưa có thì dùng ảnh phác cảnh 1."""
    for rel in (COVER, "thumbs/shot-01.jpg"):
        if os.path.exists(os.path.join(store.pdir(p["id"]), *rel.split("/"))):
            return rel
    return None


# ----------------------------------------------------------------- việc nền
def _thumbs(pid, indices=None):
    p = store.load(pid)
    shots = p["storyboard"]["shots"]
    for i in (indices if indices is not None else range(len(shots))):
        try:
            engine.thumbnail(full_spec(p, i), os.path.join(store.pdir(pid), "thumbs", "shot-%02d.jpg" % (i + 1)))
        except Exception as exc:                                     # noqa: BLE001
            print("thumbnail lỗi", pid, i, exc)
    _cover(p)
    store.update(pid, lambda q: q.__setitem__("thumbs_version", q.get("thumbs_version", 0) + 1))


def _cover(p):
    """Ảnh bìa 1080×1920 (tên video + hình cảnh mở đầu); vẽ lại cùng ảnh phác vì đều đổi theo cảnh 1."""
    if not (p.get("storyboard") or {}).get("shots"):
        return None
    path = os.path.join(store.pdir(p["id"]), *COVER.split("/"))
    try:
        return engine.cover(full_spec(p, 0), p.get("title") or p["storyboard"].get("title", ""), path)
    except Exception as exc:                                         # noqa: BLE001
        print("ảnh bìa lỗi", p["id"], exc)
        return None


# ----------------------------------------------------------------- luồng kịch bản (core/script.py)
def _write(p, feedback, previous, provider, key, stage):
    return storyboard.write_script(p["prompt"] + story.voice_block(p), p["settings"]["duration"], provider, api_key=key, feedback=feedback,
                                   previous_lines=previous, on_stage=stage, brand=brand_of(p["id"]))


def _design(pid, p, lines, title, note, provider, key, stage):
    board = storyboard.generate_from_lines(lines, provider, api_key=key, on_stage=stage, topic=p["prompt"] or None,
                                           brand=brand_of(pid), title=title, note=note,
                                           assets=asset_brand(pid, note, *lines))
    _fetch_sfx(pid, board["shots"], stage)
    return board


def _edit_one(pid, i, instruction):
    p = store.load(pid)
    shots = (p.get("storyboard") or {}).get("shots", [])
    if not 0 <= i < len(shots):
        raise HTTPException(404, "Không có cảnh này")
    if not instruction.strip():
        raise HTTPException(400, "Hãy nhập yêu cầu sửa")
    # ảnh người dùng tải lên không nằm trong schema của Claude: tách ra, sửa phần còn lại, gắn lại
    images = [e for e in shots[i]["elements"] if e.get("type") == "image"]
    board = dict(p["storyboard"], shots=[dict(s, elements=[e for e in s["elements"] if e.get("type") != "image"])
                                         for s in shots])
    own_audio = project_tts(p).get("provider") == engine.OWN_PROVIDER
    if own_audio:
        instruction += " (Giữ nguyên chính xác lời đọc: lời đọc đã được thu âm sẵn.)"
    try:
        provider, key = provider_and_key()
        with claude.track(pid, "Sửa cảnh %d bằng AI" % (i + 1)):
            shot, warnings = storyboard.edit_shot(board, i, instruction, provider, api_key=key,
                                                  brand=brand_of(pid), custom_sfx=sfx_store.index(pid),
                                                  assets=asset_brand(pid, instruction, shots[i].get("voice_text")))
    except Exception as exc:                                         # noqa: BLE001
        raise HTTPException(502, "Claude chưa sửa được cảnh này: %s" % exc)
    _fetch_sfx(pid, [shot])
    shot["elements"] = shot["elements"] + images
    if own_audio:
        shot["voice_text"] = shots[i]["voice_text"]
    prefix = "Cảnh %d" % (i + 1)

    def apply(q):
        q["storyboard"]["shots"][i] = shot
        kept = [w for w in q["storyboard"].get("warnings", []) if not w.startswith(prefix + ":")
                and not w.startswith(prefix + ",")]
        q["storyboard"]["warnings"] = kept + [w.replace("Cảnh 1", prefix, 1) for w in warnings]
    store.update(pid, apply)


script.register(KIND_ID, script.Flow(
    write=_write, design=_design, edit_one=_edit_one, thumbs=lambda pid, indices=None: _thumbs(pid, indices),
    lines_of=lambda sb: [s.get("voice_text", "") for s in sb.get("shots") or []],
    count=lambda sb: len(sb.get("shots") or []), unit="cảnh"))


def _import_job(pid, srt_text, audio_path):
    """Dự án từ phụ đề SRT (+ ghi âm riêng): cắt cảnh theo phụ đề, Claude chỉ thiết kế hình."""
    def stage(msg):
        store.update(pid, lambda q: q.update(stage=msg))
    try:
        p = store.load(pid)
        stage("Đang đọc phụ đề và chia cảnh…")
        res = importer.import_project(srt_text, audio_path, store.pdir(pid), on_stage=stage)
        provider, key = provider_and_key()
        with claude.track(pid, "Thiết kế hình cho phụ đề"):
            board = storyboard.generate_from_lines(
                res["shots_text"], provider, api_key=key, on_stage=stage,
                durations=[s["duration"] for s in res["scenes"]], topic=p["prompt"] or None,
                brand=brand_of(pid))
        _fetch_sfx(pid, board["shots"], stage)
        stage("Đang vẽ ảnh phác cho từng cảnh…")

        def apply(q):
            q.update(storyboard=board, title=board["title"])
            q["settings"]["duration"] = round(res["total"])
            if res["audio_mode"] == "own":
                q["settings"]["tts"] = {"provider": engine.OWN_PROVIDER, "voice": engine.OWN_VOICE, "speed": 1.0}
        store.update(pid, apply)
        _thumbs(pid)
        store.update(pid, lambda q: q.update(status="storyboard", stage=None, error=None))
    except Exception as exc:                                         # noqa: BLE001
        traceback.print_exc()
        store.update(pid, lambda q: q.update(status="error", stage=None, error=str(exc)))


import threading
_RENDER_GATE = threading.BoundedSemaphore(max(1,int(os.environ.get("VIDEO_RENDER_CONCURRENT","1"))))

def _render_job(pid, cancel):
    """Bọc _render_job_inner: lỗi bất ngờ không được để dự án kẹt ở trạng thái đang dựng."""
    try:
        while not _RENDER_GATE.acquire(timeout=.5):
            if cancel.is_set():
                store.cancels.pop(pid,None)
                store.update(pid,lambda q:q.update(status="storyboard",stage=None,render={"state":"cancelled"}))
                return
        try:
            _render_job_inner(pid, cancel)
        finally:
            _RENDER_GATE.release()
    except Exception as exc:                                         # noqa: BLE001
        traceback.print_exc()
        store.cancels.pop(pid, None)
        store.update(pid, lambda q: q.update(status="error", error="Dựng video bị lỗi: %s" % exc,
                                             render=dict(q.get("render") or {}, state="error")))


def _render_job_inner(pid, cancel):
    p = store.load(pid)
    d = store.pdir(pid)
    n = len(p["storyboard"]["shots"])
    st = p["settings"]
    jobs = []
    code = clip_cache.code_version(engine.SKILL_SCRIPTS, os.path.dirname(engine.__file__))
    provider = project_tts(p)["provider"]
    # lời sửa tay sau bước tạo hình có thể thêm từ mới: Claude phân tích nốt trước khi đọc (giọng tự thu thì thôi)
    said = (pronounce_ai.ensure(pid, [s["voice_text"] for s in p["storyboard"]["shots"]])
            if provider != engine.OWN_PROVIDER else {})
    run_cfg = tts_run_cfg(provider, said)
    for i in range(n):
        name = "shot-%02d" % (i + 1)
        jobs.append({"index": i, "spec": full_spec(p, i), "tts_cfg": run_cfg,
                     "audio_dir": os.path.join(d, "audio", name),
                     "out_mp4": os.path.join(d, "clips", name + ".mp4"),
                     "preview_jpg": os.path.join(d, "preview", name + ".jpg"),
                     "scale": st.get("scale", 2.0),
                     "tail": engine.END_TAIL if i == n - 1 else engine.SHOT_TAIL, "code": code})
    for sub in ("clips", "preview"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    if tts.joint(provider):
        # ElevenLabs: đọc liền lời cả video rồi cắt theo cảnh trước khi dựng (giọng kể một mạch, cảm xúc không
        # nhảy theo từng cảnh); các cảnh thấy giọng đã đúng nên không đọc lại
        todo = [j["index"] for j in jobs
                if not engine._voice_matches(os.path.join(j["audio_dir"], "voice.json"), j["spec"], run_cfg)]
        if todo:
            store.update(pid, lambda q: q.update(render=dict(q.get("render") or {}, stage="voice")))
            choice = project_tts(p)
            tts.synthesize_all(provider, run_cfg, [(j["spec"]["voice_text"], j["audio_dir"],
                                                    j["spec"].get("emotion", "")) for j in jobs],
                               todo, choice.get("voice"), choice.get("speed", 1.0))

    shots = [{"status": "queued", "frame": 0, "total": 0} for _ in range(n)]
    started = time.time()

    def publish(**extra):
        done_frames = sum(s["frame"] for s in shots)
        known = [s["total"] for s in shots if s["total"]]
        # khung của cảnh chưa biết tổng thì ước bằng trung bình các cảnh đã biết
        total_frames = sum(known) + (n - len(known)) * (sum(known) / len(known) if known else 0)
        frac = done_frames / total_frames if total_frames else 0.0
        el = time.time() - started
        eta = el * (1 - frac) / frac if frac > 0.03 else None
        snap = [dict(s) for s in shots]
        store.update(pid, lambda q: q.update(render=dict(q.get("render") or {}, shots=snap, progress=frac,
                                                         eta=eta, elapsed=el, **extra)))

    workers = max(1, min(n, (os.cpu_count() or 2) // 2, int(os.environ.get("VIDEO_RENDER_WORKERS", "3"))))
    last = [0.0]

    def on_event(e):
        s = shots[e["shot"]]
        k = e["kind"]
        if k == "voice":
            s["status"] = "voice"
        elif k == "frames":
            s.update(status="drawing", frame=e["frame"], total=e["total"])
        elif k == "preview":
            s["preview_v"] = e["frame"]
        elif k == "retry":                     # lỗi lần đầu: tự dựng lại cảnh đó
            s.update(status="retry", frame=0)
        elif k == "done":
            if e.get("reused"):                # clip cũ còn đúng: không dựng lại
                s.update(status="done", reused=True, frame=1, total=1)
            else:
                s.update(status="done", frame=s["total"] or s["frame"])
        elif k in ("error", "cancelled"):
            s["status"] = k
            if k == "error":
                s["message"] = e["message"]
        now = time.time()
        if k != "frames" or now - last[0] > 0.3:
            publish()
            last[0] = now

    def register(ev):
        store.cancels[pid] = ev
        if cancel.is_set():
            ev.set()

    failed, was_cancelled = clip_cache.run_pool(
        range(n), lambda pool, i, queue, ev: pool.submit(engine.render_shot_worker, jobs[i], queue, ev),
        on_event, register, workers)
    was_cancelled = was_cancelled or cancel.is_set()
    errors = ["Cảnh %d: %s" % (i + 1, m) for i, m in sorted(failed.items())]
    store.cancels.pop(pid, None)

    if was_cancelled:
        publish(state="cancelled")
        store.update(pid, lambda q: q.update(status="storyboard", stage=None))
        return
    if errors:
        publish(state="error")
        store.update(pid, lambda q: q.update(status="error", error="\n".join(errors)))
        return
    out = os.path.join(d, "out", "video.mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    clips = [j["out_mp4"] for j in jobs]
    opts = finish_options(store.load(pid))
    warning = None
    try:
        if opts:
            # khâu hoàn thiện (HyperFrames): mở đầu, chuyển cảnh, kết thúc, nhạc nền
            publish(state="finishing", finish_progress=0)
            try:
                finish.ensure_installed(log=lambda *a: None)
                p_now = store.load(pid)
                finish.finish(d, clips, p_now.get("title", ""), p_now["settings"].get("header", ""), opts, out,
                              on_progress=lambda f: publish(state="finishing", finish_progress=round(f, 3)),
                              cancel_event=cancel)
            except finish.FinishCancelled:
                publish(state="cancelled")
                store.update(pid, lambda q: q.update(status="storyboard", stage=None))
                return
            except Exception as exc:                                 # noqa: BLE001
                # hoàn thiện lỗi vẫn giao video: ghép thẳng các cảnh và báo lại
                warning = "Không hoàn thiện được (%s). Video được ghép thẳng các cảnh." % exc
                opts = None
        if not opts:
            publish(state="joining")
            engine.join(clips, out)
        cover = _cover(store.load(pid))
        if cover:
            engine.embed_cover(out, cover)
        publish(state="done", video="out/video.mp4", finished=time.time(), warning=warning)
        store.update(pid, lambda q: q.update(status="done", video_version=int(time.time())))
    except Exception as exc:                                         # noqa: BLE001
        publish(state="error")
        store.update(pid, lambda q: q.update(status="error", error=str(exc)))


# Mở đầu / kết thúc tắt sẵn: thẻ tiêu đề 1,6 s đẩy hook ra sau giây thứ 3, thẻ kết phá vòng loop
DEFAULT_FINISH = {"intro": False, "transitions": True, "outro": False, "music": None,
                  "outro_text": "Theo dõi để xem phần tiếp theo", "sfx": True}


def finish_settings(p):
    return dict(DEFAULT_FINISH, **(p["settings"].get("finish") or {}))


def finish_options(p):
    """Tuỳ chọn cho finish.finish, hoặc None nếu không bật gì / máy chưa đủ điều kiện."""
    f = finish_settings(p)
    if not (f["intro"] or f["transitions"] or f["outro"] or f["music"]):
        return None
    if not finish.available()[0]:
        return None
    music = os.path.join(store.pdir(p["id"]), f["music"]) if f["music"] else None
    return {"intro": f["intro"], "transitions": f["transitions"], "outro": f["outro"],
            "music": music if music and os.path.isfile(music) else None,
            "outro_text": f["outro_text"] or DEFAULT_FINISH["outro_text"], "sfx": f["sfx"],
            "frame": engine.safe_area.frame_id(p["settings"])}


# ----------------------------------------------------------------- hiệu ứng âm thanh
def _fetch_sfx(pid, shots, stage=lambda msg: None):
    """Tải về dự án những tiếng Claude yêu cầu tìm ("sfx_search") — xem core/sfx_store.py."""
    sfx_store.fetch(pid, [el for shot in shots for el in shot["elements"]], stage)


# ----------------------------------------------------------------- API: tạo dự án
class NewProject(BaseModel):
    prompt: str
    duration: int = 60
    header: str = ""
    tts: TtsChoice = TtsChoice()


class ImportProject(BaseModel):
    srt: str                     # id file .srt đã tải lên
    audio: str | None = None     # id file ghi âm (tuỳ chọn)
    topic: str = ""
    header: str = ""
    tts: TtsChoice = TtsChoice()


def _new_project(prompt, title, tts_choice, header, duration=60, **extra):
    pid = store.new_id()
    p = {"id": pid, "kind": KIND_ID, "created": time.time(), "prompt": prompt, "title": title,
         "status": "drafting", "job": "write", "busy_since": time.time(), "stage": "Đang chuẩn bị…", "error": None,
         "storyboard": None, "render": None,
         "settings": {"duration": duration, "tts": tts_choice.model_dump(), "header": header.strip(),
                      "fps": 30, "scale": 1.5}}
    p.update(extra)
    store.save(p)
    return p


@router.post("/api/projects")
def create_project(body: NewProject):
    if not body.prompt.strip():
        raise HTTPException(400, "Hãy nhập ý tưởng cho video")
    p = _new_project(body.prompt.strip(), body.prompt.strip()[:60], body.tts, body.header,
                     duration=max(15, min(body.duration, 600)))
    script.start(p["id"])
    return p


@router.post("/api/projects/import")
def import_project(body: ImportProject):
    srt_path = os.path.join(store.UPLOADS, os.path.basename(body.srt))
    if not os.path.isfile(srt_path):
        raise HTTPException(400, "Không tìm thấy file phụ đề đã tải lên")
    with open(srt_path, encoding="utf-8-sig", errors="replace") as f:
        srt_text = f.read()
    try:
        if not importer.parse_srt(srt_text):
            raise HTTPException(400, "File SRT không có dòng phụ đề nào")
    except importer.ImportFailed as exc:
        raise HTTPException(400, str(exc))
    audio_path = None
    if body.audio:
        audio_path = os.path.join(store.UPLOADS, os.path.basename(body.audio))
        if not os.path.isfile(audio_path):
            raise HTTPException(400, "Không tìm thấy file ghi âm đã tải lên")
    p = _new_project(body.topic.strip(), body.topic.strip()[:60] or "Video từ phụ đề", body.tts, body.header,
                     source={"type": "srt", "audio": bool(audio_path)}, job="design")
    store.spawn(_import_job, p["id"], srt_text, audio_path)
    return p


# ----------------------------------------------------------------- API: thương hiệu, hoàn thiện, tệp
@router.get("/api/brands")
def list_brands():
    return [{"id": b["id"], "name": b["name"], "domain": b.get("domain", ""), "about": b.get("about", ""),
             "logos": {k: v["description"] for k, v in b["logos"].items()}} for b in brands.list_brands()]


@router.get("/api/brands/{bid}/logo/{variant}")
def brand_logo(bid: str, variant: str):
    try:
        path, _ = brands.logo_path(bid, variant)
    except ValueError:
        raise HTTPException(404)
    return FileResponse(path)


@router.get("/api/finish/status")
def finish_status():
    ok, why = finish.available()
    return {"available": ok, "reason": None if ok else why}


@router.post("/api/projects/{pid}/music")
async def upload_music(pid: str, request: Request):
    store.load(pid)
    stored, name = await store.receive(request, os.path.join(store.pdir(pid), "assets"), store.AUDIO_EXT)
    return {"path": "assets/" + stored, "name": name}


@router.post("/api/projects/{pid}/assets")
async def upload_asset(pid: str, request: Request):
    """Ảnh người dùng tải lên để vẽ trong cảnh; trả về đường dẫn tương đối trong dự án."""
    store.load(pid)
    stored, name = await store.receive(request, os.path.join(store.pdir(pid), "assets"), store.IMAGE_EXT)
    return {"path": "assets/" + stored, "name": name}


# ----------------------------------------------------------------- API: kịch bản, cài đặt, dựng
class StoryboardIn(BaseModel):
    title: str
    shots: list


class FinishSettings(BaseModel):
    intro: bool = False
    transitions: bool = True
    outro: bool = False
    music: str | None = None        # đường dẫn tương đối trong dự án (assets/...)
    outro_text: str = DEFAULT_FINISH["outro_text"]
    sfx: bool = True                # tiếng gắn theo phần tử (skill/scripts/sfx.py)


class ProjectSettings(BaseModel):
    fps: int | None = None
    scale: float | None = None
    tts: TtsChoice | None = None
    header: str | None = None
    finish: FinishSettings | None = None
    brand: str | None = None        # id bộ thương hiệu, "" = không có
    frame: str | None = None        # "4x5" | "9x16" | "9x16_full" (skill/scripts/safe_area.py)
    watermark: bool | None = None   # logo nhỏ góc trên bên phải mọi cảnh


class AiEdit(BaseModel):
    instruction: str


@router.put("/api/projects/{pid}/storyboard")
def put_storyboard(pid: str, body: StoryboardIn):
    p = store.load(pid)
    store.ensure_idle(p)
    old = (p.get("storyboard") or {}).get("shots", [])
    changed = [i for i, s in enumerate(body.shots) if i >= len(old) or s != old[i]]
    store.update(pid, lambda q: q.update(storyboard=dict(q["storyboard"] or {}, title=body.title,
                                                         shots=body.shots), title=body.title,
                                         status="storyboard"))
    store.spawn(_thumbs, pid, changed)
    return store.load(pid)


@router.put("/api/projects/{pid}/settings")
def put_settings(pid: str, body: ProjectSettings):
    p = store.load(pid)
    store.ensure_idle(p)

    if body.fps is not None and body.fps not in (30,60):
        raise HTTPException(400,"FPS must be 30 or 60")
    if body.scale is not None and body.scale not in (1.0,1.5,2.0):
        raise HTTPException(400,"Scale must be 1, 1.5 or 2")

    def apply(q):
        if body.fps is not None: q["settings"]["fps"]=body.fps
        if body.scale is not None: q["settings"]["scale"]=body.scale
        if body.tts is not None:
            q["settings"]["tts"] = body.tts.model_dump()
        if body.header is not None:
            q["settings"]["header"] = body.header.strip()
        if body.finish is not None:
            q["settings"]["finish"] = body.finish.model_dump()
        if body.brand is not None:
            q["settings"]["brand"] = body.brand
        if body.watermark is not None:
            q["settings"]["watermark"] = body.watermark
        if body.frame is not None:
            q["settings"]["frame"] = body.frame
    if body.frame is not None and (body.frame not in engine.safe_area.FRAMES or body.frame == "cover"):
        raise HTTPException(400, "Khung không hợp lệ")
    if body.brand:
        try:
            brands.load(body.brand)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    store.update(pid, apply)
    if (body.header is not None and body.header.strip() != p["settings"].get("header", "")) or \
            body.brand is not None or body.watermark is not None or body.frame is not None:
        store.spawn(_thumbs, pid)                # dòng series, logo góc và khung nằm trong ảnh phác
    return store.load(pid)


@router.post("/api/projects/{pid}/shots/{i}/ai")
def ai_edit_shot(pid: str, i: int, body: AiEdit):
    store.ensure_idle(store.load(pid))
    _edit_one(pid, i, body.instruction)
    store.update(pid, lambda q: q.update(status="storyboard"))
    _thumbs(pid, [i])
    return store.load(pid)


@router.post("/api/projects/{pid}/shots/{i}/voice")
def voice_preview(pid: str, i: int):
    p = store.load(pid)
    spec = full_spec(p, i)
    cfg = tts_run_cfg(spec["tts"]["provider"], p.get("pronounce"))
    out = os.path.join(store.pdir(pid), "audio", "shot-%02d" % (i + 1))
    try:
        if not engine._voice_matches(os.path.join(out, "voice.json"), spec, cfg):
            engine.synth_voice(spec, out, tts_cfg=cfg)
    except Exception as exc:                                         # noqa: BLE001
        raise HTTPException(502, "Không tạo được giọng đọc: %s" % exc)
    return {"url": "/api/projects/%s/file/audio/shot-%02d/voice.mp3?v=%d" % (pid, i + 1, int(time.time()))}


@router.post("/api/projects/{pid}/render")
def start_render(pid: str):
    p = store.load(pid)
    store.ensure_idle(p)
    script.ensure_designed(p)
    if not (p.get("storyboard") or {}).get("shots"):
        raise HTTPException(400, "Chưa có kịch bản")
    cancel = threading.Event()
    store.cancels[pid] = cancel
    store.update(pid, lambda q: q.update(status="rendering", error=None,
                                         render={"state": "running", "started": time.time(), "progress": 0}))
    store.spawn(_render_job, pid, cancel)
    return store.load(pid)
