"""OpenAI-compatible image provider, with explicit configured credential only."""
import base64, hashlib, io, json, os, tempfile, threading, urllib.request
from pathlib import Path
from PIL import Image
import numpy as np

MODEL=os.environ.get("STICKMAN_IMAGE_MODEL","gpt-image-2")
BASE=os.environ.get("STICKMAN_IMAGE_BASE_URL","https://gpt.theloi.io.vn/v1").rstrip("/")
MAX_BYTES=20*1024*1024
LOCK=threading.Lock()
STYLE="Original minimal Vietnamese 2D cartoon explainer, clean rounded dark outlines, round expressive face, actual collared shirt or cardigan and trousers with cuffs and shoes, simple shapes, flat colors, isolated full body centered with generous margins, transparent background or pure solid chroma green #00FF00, no green clothes, no text, no watermark."
def store_image(raw,root,key=None):
    if not 0<len(raw)<=MAX_BYTES:raise ValueError("Invalid image size")
    with Image.open(io.BytesIO(raw)) as source:
        if source.width*source.height>16_000_000:raise ValueError("Image too large")
        im=source.convert("RGBA")
    a=np.array(im)
    # Green key only if no meaningful alpha already exists; do not remove green in an already cut out sprite.
    if a[:,:,3].min()==255:
        r,g,b=a[:,:,0].astype("int16"),a[:,:,1].astype("int16"),a[:,:,2].astype("int16")
        mask=(g>130)&(g-r>50)&(g-b>50)
        if mask.mean()<.10:raise ValueError("Image needs transparency or uniform green background")
        a[:,:,3][mask]=0
        im=Image.fromarray(a)
    box=im.getbbox()
    if not box:raise ValueError("Empty character")
    im=im.crop(box)
    im.thumbnail((1200,1600),Image.Resampling.LANCZOS)
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    name=key or hashlib.sha256(raw).hexdigest()[:32]
    path=root/(name+".png")
    with tempfile.NamedTemporaryFile(dir=root,suffix=".png",delete=False) as f:tmp=f.name
    try:im.save(tmp);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return name
def generate(prompt,root):
    key=os.environ.get("STICKMAN_IMAGE_API_KEY")
    if not key:raise RuntimeError("Chưa cấu hình STICKMAN_IMAGE_API_KEY")
    if not isinstance(prompt,str) or not 1<=len(prompt)<=1800:raise ValueError("Invalid prompt")
    cache=hashlib.sha256((BASE+MODEL+STYLE+prompt).encode()).hexdigest()[:32]
    root=Path(root)
    with LOCK:
        if (root/(cache+".png")).is_file():return {"id":cache,"cached":True}
        body=json.dumps({"model":MODEL,"prompt":STYLE+" "+prompt,"n":1,"size":"1024x1024","quality":"high","response_format":"b64_json"}).encode()
        req=urllib.request.Request(BASE+"/images/generations",body,{"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=150) as response:
            raw=response.read(MAX_BYTES*2)
        data=json.loads(raw)
        img=base64.b64decode(data["data"][0]["b64_json"],validate=True)
        return {"id":store_image(img,root,cache),"cached":False}
