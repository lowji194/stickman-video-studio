"""Durable private editorial queue. No transcript copying or automatic social posting."""
import argparse, contextlib, datetime, fcntl, hashlib, json, os, re, subprocess, sys, tempfile, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

HERE=Path(__file__).resolve().parent
REPO=HERE.parent
ROOT=Path(os.environ.get("STICKMAN_WORKFLOW_DATA","/srv/stickman-workflow"))
SETTINGS=json.loads((HERE/"settings.json").read_text())
SOURCES=json.loads((HERE/"sources.json").read_text())
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def atomic(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    with os.fdopen(fd,'w') as f:json.dump(v,f,ensure_ascii=False,indent=2)
    os.replace(tmp,p)
@contextlib.contextmanager
def state():
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (ROOT/"queue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        path=ROOT/"queue.json"
        data=json.loads(path.read_text()) if path.exists() else {"jobs":{},"scans":{}}
        yield data
        atomic(path,data)
        snapshot=os.environ.get("STICKMAN_WORKFLOW_SNAPSHOT")
        if snapshot:
            import grp
            snap=Path(snapshot)
            safe={"settings":SETTINGS,"scans":data["scans"],"jobs":list(data["jobs"].values()),"updated":now()}
            # Only queue metadata, never credentials or the private storyboard.
            fd,tmp=tempfile.mkstemp(dir=snap.parent)
            try:
                with os.fdopen(fd,'w') as f:json.dump(safe,f,ensure_ascii=False)
                os.chmod(tmp,0o640);os.chown(tmp,-1,grp.getgrnam("www").gr_gid)
                os.replace(tmp,snap)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
def add(d,key,title,**kw):
    if key in d["jobs"]:return False
    d["jobs"][key]={"id":key,"title":title,"status":"research","created":now(),**kw}
    return True
def feed(source):
    ns={"a":"http://www.w3.org/2005/Atom","yt":"http://www.youtube.com/xml/schemas/2015","m":"http://search.yahoo.com/mrss/"}
    url="https://www.youtube.com/feeds/videos.xml?channel_id="+source["channel_id"]
    try:
        with urllib.request.urlopen(url,timeout=12) as r:root=ET.fromstring(r.read(1000000))
        rows=[]
        for e in root.findall("a:entry",ns):
            vid=e.findtext("yt:videoId",namespaces=ns)
            title=e.findtext("a:title",namespaces=ns)
            if not vid or not title:continue
            stats=e.find("m:group/m:community/m:statistics",ns)
            rows.append({"video_id":vid,"title":title,"published":e.findtext("a:published",namespaces=ns),"views":int(stats.get("views","0")) if stats is not None else None})
        return source,rows,None
    except Exception as e:return source,[],type(e).__name__
MATCH=re.compile(r"lừa|lư[̉]a|lừa đảo|bẫy|cạm|đa cấp|tín dụng|vay|cá độ|cờ bạc|nợ|scam|fraud|phishing|deepfake|debt|ponzi|trap|giả danh|chiếm đoạt|việc nhẹ|tiền bạc",re.I)
def sync():
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(feed,SOURCES))
    with state() as d:
        count=0
        for s,rows,error in results:
            d["scans"][s["channel_id"]]={"name":s["name"],"at":now(),"count":len(rows),"error":error}
            for row in rows:
                if s["role"]=="visual_reference" or not MATCH.search(row["title"]):continue
                count+=add(d,"yt-"+row["video_id"],row["title"],category="chờ phân loại",sources=["https://www.youtube.com/watch?v="+row["video_id"]],channel=s["name"],source_role=s["role"],views=row["views"],source_published=row["published"],angle="Chỉ lấy chủ đề, xác minh nguồn độc lập.",priority=s["priority"])
        print(json.dumps({"new":count,"scans":d["scans"]},ensure_ascii=False))
def load_job(d,key):
    if key not in d["jobs"]:raise ValueError("Unknown job")
    return d["jobs"][key]
def brief(key):
    with state() as d:j=load_job(d,key).copy()
    print((HERE/"editorial.md").read_text()+"\n## Đề tài\n"+json.dumps(j,ensure_ascii=False,indent=2))
def backend():
    sys.path[:0]=[str(REPO/"app/backend"),str(REPO/"skill/scripts")]
    from kinds.cartoon.api import clean,export
    return clean,export
def submit(key,file):
    clean,_=backend()
    packet=json.loads(Path(file).read_text());board=packet["board"]
    board.update(complete_story=True,frame="auto",fps=60)
    if not isinstance(packet.get("source_urls"),list) or not packet["source_urls"] or not all(isinstance(s,str) and s.startswith("https://") for s in packet["source_urls"]):raise ValueError("Sources required")
    for field in ("title","description","originality_note"):
        if not str(packet.get(field,"")).strip():raise ValueError("Missing "+field)
    if board["scenes"][-1].get("tail",0)<2.5:raise ValueError("Final tail must be >=2.5")
    clean(board)
    from cartoon_beats import resolve
    for scene in board["scenes"]:
        words=[{"w":w,"t":i*.28,"d":.28} for i,w in enumerate(scene["voice_text"].split())]
        resolve(scene,{"words":words})
    with state() as d:
        j=load_job(d,key)
        if j["status"] in ("rendering","published"):raise ValueError("Job locked")
        path=ROOT/"jobs"/key/"packet.json";atomic(path,packet)
        j.update(status="script_review",updated=now(),title=packet["title"],source_urls=packet["source_urls"])
def transition(key,expect,target,note=None):
    with state() as d:
        j=load_job(d,key)
        if j["status"] not in expect:raise ValueError("Invalid transition "+j["status"])
        j.update(status=target,updated=now())
        if note:j["note"]=note
def render(key):
    _,export=backend()
    with state() as d:
        j=load_job(d,key)
        if j["status"] not in ("approved","render_failed"):raise ValueError("Script approval required")
        j.update(status="rendering",updated=now())
    path=ROOT/"jobs"/key
    try:
        packet=json.loads((path/"packet.json").read_text())
        if not os.environ.get("THELOI_TTS_API_KEY"):
            config=os.environ.get("STICKMAN_SAYDI_CONFIG_FILE")
            if config:
                key_value=json.loads(Path(config).read_text()).get("api_key")
                if key_value:os.environ["THELOI_TTS_API_KEY"]=key_value
        def progress(i,step):
            with state() as d:
                load_job(d,key).update(progress={"scene":i+1,"total":len(packet["board"]["scenes"]),"step":step},updated=now())
        out=export(packet["board"],path/"render",progress=progress)
        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(out),"-f","null","-"],check=True)
        probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(out)]))
        v=next(s for s in probe["streams"] if s["codec_type"]=="video")
        a=next(s for s in probe["streams"] if s["codec_type"]=="audio")
        plan=json.loads((path/"render/production-plan.json").read_text())
        assert int(v["nb_frames"])==plan["frames"] and v["avg_frame_rate"]=="60/1"
        assert (v["width"],v["height"])==((1080,1920) if plan["duration"]<=180 else (1920,1080))
        assert abs(float(v["duration"])-float(a["duration"]))<.05
        atomic(path/"qa.json",{"technical":"pass","plan":plan,"visual_review":"pending","at":now()})
        with state() as d:load_job(d,key).update(status="video_review",plan=plan,updated=now())
    except BaseException:
        transition(key,["rendering"],"render_failed","Render or technical QA failed; inspect local logs")
        raise
def main():
    p=argparse.ArgumentParser();p.add_argument("command",choices=["init","sync","status","brief","submit","approve","render","review","reject","recover","publish-record"]);p.add_argument("key",nargs="?");p.add_argument("value",nargs="?");p.add_argument("--platform",choices=SETTINGS["targets"]);args=p.parse_args()
    cmd,key,val=args.command,args.key,args.value
    if cmd=="init":
        with state() as d:
            for row in json.loads((HERE/"seed.json").read_text()):
                row=dict(row);k=row.pop("key");add(d,k,**row)
    elif cmd=="sync":sync()
    elif cmd=="status":
        with state() as d:print(json.dumps({"settings":SETTINGS,**d},ensure_ascii=False,indent=2))
    elif cmd=="brief":brief(key)
    elif cmd=="submit":submit(key,val)
    elif cmd=="approve":transition(key,["script_review"],"approved",val or "Editorial review completed")
    elif cmd=="render":render(key)
    elif cmd=="review":
        if not val:raise ValueError("Visual QA note required")
        transition(key,["video_review"],"ready_to_publish",val)
    elif cmd=="reject":
        if not val:raise ValueError("Reason required")
        transition(key,["script_review","video_review"],"research",val)
    elif cmd=="recover":
        if val!="worker-stopped":raise ValueError("Confirm worker stopped")
        transition(key,["rendering"],"render_failed","Operator recovery")
    elif cmd=="publish-record":
        from urllib.parse import urlparse
        host=urlparse(val or "").hostname or ""
        allowed=("youtube.com","youtu.be") if args.platform=="youtube" else ("facebook.com","fb.watch")
        if not args.platform or not val or not val.startswith("https://") or not any(host==x or host.endswith("."+x) for x in allowed):raise ValueError("Actual publication URL and matching platform required")
        with state() as d:
            j=load_job(d,key)
            if j["status"] not in ("ready_to_publish","published"):raise ValueError("Visual review required")
            j.setdefault("publication_urls",{})[args.platform]=val
            if all(x in j["publication_urls"] for x in SETTINGS["targets"]):j["status"]="published"
            j["updated"]=now()
if __name__=="__main__":main()
