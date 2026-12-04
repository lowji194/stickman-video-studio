"""Local cartoon template studio: reusable sprites, previews and real narrated exports."""
import json, os, sys, shutil, tempfile, threading, subprocess, uuid
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel
from core import store
from kinds.handdrawn.engine import SKILL_SCRIPTS
from cartoon_v3 import compose,validate,encode_scene,safe_asset,PALETTE,MOODS,POSES,BACKGROUNDS,FRAMES
from cartoon_beats import resolve,PROPS
from cartoon_costumes import ROLE_LABELS
from cartoon_mux import join_clips
from cartoon_director import output_plan,estimate_duration
from cartoon_story import scene_duration
from ffmpeg_util import ffmpeg_exe
from . import provider
import tts

router=APIRouter()
ROOT=Path(store.DATA)/"cartoon"
ASSETS=ROOT/"assets"
EXAMPLE=Path(SKILL_SCRIPTS).parents[1]/"examples/cartoon/shark-thuy.json"
GATE=threading.Lock()
def clean(board):
    try:
        validate(board)
        for s in board['scenes']:
            for a in s['actors']:
                if a.get('asset'):safe_asset(ASSETS,a['asset'])
        return board
    except (ValueError,TypeError,AttributeError,KeyError) as exc:raise HTTPException(400,str(exc))
@router.get("/cartoon",response_class=HTMLResponse)
def studio():return Path(__file__).with_name("studio.html").read_text()
@router.get("/api/cartoon/catalog")
def catalog():return {"roles":list(PALETTE),"role_labels":ROLE_LABELS,"moods":MOODS,"poses":POSES,"backgrounds":BACKGROUNDS,"props":PROPS,"frames":FRAMES,"image_model":provider.MODEL,"image_configured":bool(os.environ.get("STICKMAN_IMAGE_API_KEY"))}
@router.get("/api/cartoon/example")
def example(topic:str="shark-thuy"):
    if topic not in ("shark-thuy","cambodia-scam","cambodia-v33","online-shopping-v33","cambodia-v34","online-shopping-v34"):raise HTTPException(404,"Unknown example")
    return json.loads(EXAMPLE.with_name(topic+".json").read_text())
@router.get("/api/cartoon/assets")
def assets():return [{"id":p.stem,"url":"/api/cartoon/assets/"+p.stem} for p in sorted(ASSETS.glob("*.png"))]
@router.get("/api/cartoon/assets/{asset}")
def asset(asset:str):
    try:return FileResponse(safe_asset(ASSETS,asset),media_type="image/png")
    except ValueError:raise HTTPException(404,"Asset not found")
@router.post("/api/cartoon/assets/import")
async def import_asset(request:Request):
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>provider.MAX_BYTES:raise HTTPException(413,"Image too large")
    try:return {"id":provider.store_image(bytes(raw),ASSETS)}
    except Exception:raise HTTPException(400,"Ảnh phải hợp lệ, nền trong suốt hoặc nền xanh")
class Prompt(BaseModel):
    prompt:str
@router.post("/api/cartoon/assets/generate")
def generate(body:Prompt):
    try:return provider.generate(body.prompt,ASSETS)
    except ValueError as e:raise HTTPException(400,str(e))
    except RuntimeError as e:raise HTTPException(503,str(e))
    except Exception:raise HTTPException(502,"Image Provider failed")
@router.post("/api/cartoon/preview")
def preview(board:dict):
    import io
    b=clean(board);index=board.get('preview_index',0)
    if not isinstance(index,int) or not 0<=index<len(b['scenes']):raise HTTPException(400,'Invalid scene index')
    s=dict(b['scenes'][index],layout_policy='adaptive')
    plan=output_plan(b['scenes'],[estimate_duration(x) for x in b['scenes']],b.get('fps',60))
    tokens=s['voice_text'].split();duration=max(2,len(tokens)*.28)
    try:s=resolve(s,{'words':[{'w':w,'t':i*.28} for i,w in enumerate(tokens)]})
    except ValueError as e:raise HTTPException(400,str(e))
    img=compose(s,duration*.55,duration,plan['frame'],asset_root=ASSETS)
    img.thumbnail((960,960))
    f=io.BytesIO();img.save(f,format='PNG');return Response(f.getvalue(),media_type="image/png")
def export(board,root,asset_root=ASSETS,progress=None):
    validate(board);root=Path(root);root.mkdir(parents=True,exist_ok=True)
    prepared=[];clips=[];fps=board.get("fps",60)
    # Preflight all narration before making the aspect ratio decision.
    for i,s in enumerate(board['scenes']):
        d=root/f"scene-{i:02d}";d.mkdir(exist_ok=True)
        if progress:progress(i,"tts")
        v=tts.synthesize("saydi",{"guidance_scale":2.8,"sentence":450,"paragraph":650},s["voice_text"],str(d),"vi-giong-ke-chuyen-thoi-su",.95)
        duration=scene_duration(s,v,d/"voice.mp3")
        resolve(s,v)
        prepared.append((dict(s,layout_policy='adaptive'),d,v,duration))
    plan=output_plan(board['scenes'],[p[3] for p in prepared],fps)
    (root/"production-plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2))
    for i,(s,d,v,_) in enumerate(prepared):
        if progress:progress(i,"render")
        p=d/"clip.mp4";encode_scene(s,v,d/"voice.mp3",p,plan["frame"],fps,asset_root)
        clips.append(p)
    return join_clips(clips,root/"video.mp4",fps)

@router.post("/api/cartoon/render")
def render(board:dict):
    b=clean(board)
    if not GATE.acquire(blocking=False):raise HTTPException(409,"Đang render video khác")
    job=uuid.uuid4().hex;d=ROOT/"jobs"/job;d.mkdir(parents=True)
    def state(status,**kw):
        tmp=d/"state.tmp";tmp.write_text(json.dumps({"status":status,**kw},ensure_ascii=False));os.replace(tmp,d/"state.json")
    def run():
        try:
            state("running")
            export(b,d,progress=lambda i,step:state("running",scene=i+1,total=len(b['scenes']),step=step))
            state("done",url=f"/api/cartoon/jobs/{job}/video",plan=json.loads((d/"production-plan.json").read_text()))
        except Exception as e:
            state("error",error=type(e).__name__)
        finally:GATE.release()
    state("queued");threading.Thread(target=run,daemon=True).start()
    return {"id":job}
def job_dir(job):
    if len(job)!=32 or any(c not in '0123456789abcdef' for c in job):raise HTTPException(404)
    d=ROOT/"jobs"/job
    if not d.is_dir():raise HTTPException(404)
    return d
@router.get("/api/cartoon/jobs/{job}")
def job_status(job:str):return json.loads((job_dir(job)/"state.json").read_text())
@router.get("/api/cartoon/jobs/{job}/video")
def video(job:str):
    d=job_dir(job)
    if not (d/"video.mp4").is_file():raise HTTPException(404)
    return FileResponse(d/"video.mp4",media_type="video/mp4",filename="cartoon.mp4")
