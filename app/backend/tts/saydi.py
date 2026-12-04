"""Saydi gateway: MP3 plus estimated timing from audio silences."""
import os
from . import common
DEFAULT_VOICE="vi-giong-ke-chuyen-thoi-su"
DEFAULT_URL="https://theloi.io.vn/ajx/tts/api.php"
META={"id":"saydi","name":"SaydiVoice","description":"Giọng đọc SaydiVoice qua API nội bộ. Mốc từ ước lượng.","free":False,"timestamps":"estimated","fields":[{"key":"api_key","label":"API key","type":"password","required":True,"default":"","options":[],"help":"Khoá gateway SaydiVoice."}],"voices":[{"id":v,"label":n,"gender":"nam"} for v,n in [(DEFAULT_VOICE,"Giọng Kể Chuyện Thời Sự"),("vi-rin-dinh-deep-warm-and-serious","Rin Đinh"),("vi-hn-anh-khoi-2","Anh Khôi"),("vi-adam-cam-xuc","Adam cảm xúc")]],"voice_field_hint":"Voice ID từ kho SaydiVoice"}
MAX_CONCURRENCY=2
NATIVE_ENGLISH=True
def signature(cfg,voice,speed):
    return "saydi:%s:%s:%s:%s:%s"%(voice or DEFAULT_VOICE,common.speed_str(speed),cfg.get("guidance_scale",2.8),cfg.get("sentence",450),cfg.get("paragraph",650))
def synthesize(cfg,text,out_dir,voice,speed,log=None,opener=None):
    key=cfg.get("api_key") or os.environ.get("THELOI_TTS_API_KEY")
    if not key:raise common.TTSError("Thiếu API key SaydiVoice")
    payload={"text":text,"voice_id":voice or DEFAULT_VOICE,"speed":float(speed),"guidance_scale":float(cfg.get("guidance_scale",2.8)),"breaks":{"sentence":int(cfg.get("sentence",450)),"paragraph":int(cfg.get("paragraph",650))}}
    import urllib.request,json
    req=urllib.request.Request(DEFAULT_URL,data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"audio/mpeg"})
    with urllib.request.urlopen(req,timeout=150) as response:
        body=response.read();ctype=response.headers.get("Content-Type","")
    if not body or body[:1]==b"{" or not ctype.startswith("audio/"):
        raise common.TTSError("SaydiVoice không trả audio")
    return common.finalize_estimated(out_dir,text,body,signature(cfg,voice,speed))
