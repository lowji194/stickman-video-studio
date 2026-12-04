"""Original flat-cartoon template: articulated clothes, faces, actors and camera.
Coordinates are normalized per output frame; no network or image model during render.
"""
from functools import lru_cache
from pathlib import Path
import math, json, subprocess, os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from ffmpeg_util import ffmpeg_exe

FONTS=Path(__file__).resolve().parents[1]/'assets/fonts'
INK='#252731'
SKIN='#FFD8BD'
PALETTE={
    'minh':{'shirt':'#70A7DD','dark':'#315F96','hair':'#34313C','skin':'#FFD8BD','pants':'#394459','outfit':'shirt'},
    'lan':{'shirt':'#E58D9B','dark':'#B85F73','hair':'#65473E','skin':'#F9CBAF','pants':'#4A4959','outfit':'cardigan'},
    'advisor':{'shirt':'#4D586E','dark':'#32394B','hair':'#292D37','skin':'#EDC3A6','pants':'#373D50','outfit':'suit'},
    'worker':{'shirt':'#82B6A1','dark':'#4B8574','hair':'#403A38','skin':'#EBC3A3','pants':'#46546A','outfit':'tee'},
}
MOODS=('neutral','happy','worried','sad','thinking','surprised','angry','determined')
POSES=('idle','talk','phone','think','point','document','give','walk','stop')
BACKGROUNDS=('office','home','street','meeting','plain')
FRAMES={'16:9':(1920,1080),'9:16':(1080,1920),'4:5':(1080,1350)}
def curve(p0,p1,p2,p3,n=14):
    return [((1-t)**3*p0[0]+3*(1-t)**2*t*p1[0]+3*(1-t)*t*t*p2[0]+t**3*p3[0],
             (1-t)**3*p0[1]+3*(1-t)**2*t*p1[1]+3*(1-t)*t*t*p2[1]+t**3*p3[1]) for t in (i/n for i in range(n+1))]
def smooth(points):
    out=[points[0]]
    for i in range(1,len(points)-2,3):
        out.extend(curve(points[i-1],*points[i:i+3])[1:])
    if (len(points)-1)%3:out.extend(points[-((len(points)-1)%3):])
    return out
class Pen:
    def __init__(self,im,s=2):
        self.im=im;self.d=ImageDraw.Draw(im);self.s=s
    def pts(self,p):return [(round(x*self.s),round(y*self.s)) for x,y in p]
    def box(self,b):return tuple(round(x*self.s) for x in b)
    def path(self,p,fill,stroke=INK,w=4):
        q=self.pts(p); self.d.polygon(q,fill=fill)
        if stroke:self.line(p+[p[0]],stroke,w)
    def line(self,p,c=INK,w=4):
        q=self.pts(p);n=max(1,round(w*self.s));self.d.line(q,fill=c,width=n,joint='curve')
        r=n/2
        for x,y in (q[0],q[-1]):self.d.ellipse((x-r,y-r,x+r,y+r),fill=c)
    def ellipse(self,b,fill,stroke=INK,w=4):
        self.d.ellipse(self.box(b),fill=fill,outline=stroke,width=max(1,round(w*self.s)))
    def rr(self,b,r,fill,stroke=None,w=3):
        self.d.rounded_rectangle(self.box(b),radius=round(r*self.s),fill=fill,outline=stroke,width=max(1,round(w*self.s)))
    def tube(self,p,fill,width,outline=4):
        self.line(p,INK,width+outline*2);self.line(p,fill,width)
def outline(p,shape,fill,w=4):p.path(smooth(shape),fill,w=w)

@lru_cache(maxsize=64)
def head(role,mood,blink,mouth):
    c=PALETTE[role];im=Image.new('RGBA',(560,510));p=Pen(im)
    # hair behind ears, then asymmetric rounded head.
    if role=='lan':
        outline(p,[(36,112),(27,22),(76,8),(140,10),(208,4),(246,44),(247,120),(253,190),(222,231),(177,226),(99,239),(42,227),(36,112)],c['hair'])
    p.ellipse((27,111,65,162),c['skin']);p.ellipse((215,111,251,162),c['skin'])
    outline(p,[(44,106),(36,49),(80,24),(139,23),(200,22),(239,53),(236,114),(243,177),(205,220),(140,228),(75,224),(34,182),(44,106)],c['skin'],5)
    if role=='lan':
        outline(p,[(43,120),(24,65),(64,21),(125,18),(185,5),(233,32),(240,89),(244,119),(237,132),(225,136),(214,102),(184,79),(155,56),(128,87),(87,97),(52,117),(43,120)],c['hair'],5)
    else:
        outline(p,[(43,119),(24,80),(42,37),(74,28),(87,10),(146,13),(175,25),(220,17),(245,48),(240,100),(237,122),(229,134),(221,111),(221,87),(206,68),(200,65),(179,88),(148,91),(124,73),(97,93),(68,95),(53,108),(50,119),(46,122),(43,119)],c['hair'],5)
    # brows and eyes; one eyebrow path per side, no overlaps
    worried=mood in ('worried','sad','thinking')
    stern=mood in ('angry','determined')
    for i,x in enumerate((104,178)):
        if worried:
            dy=1 if i==0 else -1;p.line([(x-15,111+dy*6),(x,103),(x+14,109-dy*5)],INK,6)
        elif stern:
            p.line([(x-15,102 if i==0 else 112),(x+15,112 if i==0 else 102)],INK,6)
        else:p.line(curve((x-15,108),(x-7,99),(x+7,99),(x+15,108)),INK,5)
        if blink or mood=='happy' and mouth==2:p.line(curve((x-9,130),(x-4,121),(x+4,121),(x+9,130)),INK,5)
        else:
            p.ellipse((x-7,120,x+7,137),INK,None)
    if mouth or mood=='surprised':
        p.ellipse((128,159,154,184 if mouth==2 or mood=='surprised' else 174),'#532F3B',INK,3)
        if mouth==2:p.ellipse((134,172,148,180),'#EF8F99',None)
    elif mood in ('sad','worried','angry'):p.line(curve((127,177),(134,161),(147,161),(156,175)),INK,4)
    elif mood=='thinking':p.line([(129,173),(151,169)],INK,4)
    else:p.line(curve((125,164),(132,181),(147,181),(157,164)),INK,4)
    return im

@lru_cache(maxsize=48)
def actor(role,mood,pose,tick):
    c=PALETTE[role];im=Image.new('RGBA',(720,1240));p=Pen(im)
    t=tick/12; swing=math.sin(t*math.pi*2); walk=pose=='walk'; gesture=math.sin(t*3.6)
    # Legs and shoes, articulated as thick clean shapes with consistent outline.
    for side in (-1,1):
        hip=(180+side*29,425);knee=(180+side*35+(swing*19*side if walk else 0),510)
        foot=(180+side*45+(swing*34*side if walk else 0),584-(max(0,swing*side)*15 if walk else 0))
        p.tube([hip,knee,foot],c['pants'],33,4)
        x,y=foot;p.rr((x-18,y-4,x+24,y+15),8,'#292E3A',INK,4)
        p.line([(x-9,y+9),(x+16,y+9)],'#E7E9EE',2)
    # back arm and neck
    p.rr((157,224,203,272),14,c['skin'],INK,4)
    # fitted shoulders, rounded hem, seam detail; actual clothing shape
    outline(p,[(112,265),(120,248),(143,242),(160,243),(173,260),(192,260),(204,243),(224,243),(245,249),(250,266),(266,302),(255,385),(245,430),(220,449),(143,449),(115,432),(106,375),(96,305),(112,265)],c['shirt'],5)
    if c['outfit']=='cardigan':
        p.path([(158,249),(180,271),(202,249),(207,440),(153,440)],'#FFF8F2',INK,3)
        p.line([(150,260),(146,437)],c['dark'],4);p.line([(210,260),(215,437)],c['dark'],4)
    elif c['outfit']=='tee':
        p.line(curve((158,245),(162,278),(198,278),(204,245)),INK,4)
    else:
        p.path([(157,245),(180,270),(148,290),(138,262)],'#F7F7F8' if c['outfit']=='suit' else c['dark'],INK,3)
        p.path([(204,245),(180,270),(212,290),(222,262)],'#F7F7F8' if c['outfit']=='suit' else c['dark'],INK,3)
        if c['outfit']=='suit':
            p.path([(157,245),(180,270),(204,245),(189,332),(180,365),(166,332)],'#F8F9FA',INK,3)
            p.path([(178,271),(187,271),(192,317),(181,335),(170,317)],'#6A91D2',INK,2)
            p.path([(145,254),(157,252),(180,365),(153,337),(158,321),(137,304)],c['dark'],INK,3)
            p.path([(215,254),(204,252),(180,365),(207,337),(202,321),(224,304)],c['dark'],INK,3)
        else:
            p.line([(180,270),(180,440)],c['dark'],3)
            for yy in (306,342,378,414):p.ellipse((176,yy-3,182,yy+3),'#F5F7FA',c['dark'],1)
            p.rr((203,304,233,331),3,c['shirt'],INK,2)
            p.line([(204,310),(231,310)],c['dark'],2)
    p.line([(125,431),(235,431)],c['dark'],3)
    # Arms: individual upper arm / forearm / hand; sleeves and cuffs.
    for side in (-1,1):
        sh=(180+side*66,273)
        elbow=(180+side*83,343);hand=(180+side*72,411)
        if walk: elbow=(elbow[0]+side*swing*18,337);hand=(hand[0]+side*swing*30,395)
        if side==1 and pose in ('talk','point','stop','give'):
            elbow=(263,337+gesture*7);hand=(304,288+gesture*13) if pose!='give' else (321,350+gesture*9)
        if side==1 and pose in ('phone','think'):
            elbow=(267,337);hand=(237,209+gesture*5) if pose=='phone' else (211,232+gesture*3)
        if pose=='document':
            elbow=(180+side*91,339);hand=(180+side*43,365+gesture*3)
        sleeve=c['shirt']
        p.tube([sh,elbow],sleeve,31,4)
        p.tube([elbow,hand],sleeve,26,4)
        p.ellipse((hand[0]-17,hand[1]-15,hand[0]+17,hand[1]+17),c['skin'],INK,4)
        if pose=='phone' and side==1:
            x,y=hand;p.rr((x-13,y-34,x+17,y+18),6,'#303746',INK,3);p.rr((x-8,y-29,x+12,y+10),3,'#C1E1F0');p.ellipse((x,y+12,x+4,y+16),'#FFF',None)
        if pose=='point' and side==1:
            x,y=hand;p.tube([(x+7,y-7),(x+35,y-24)],c['skin'],9,3)
    if pose=='document':
        p.path([(139,323),(220,320),(227,399),(145,405)],'#FFFDF7',INK,4)
        for yy in (340,352,364,376):p.line([(153,yy),(211,yy-3)],'#A5B5C6',3)
        for x in (137,223):p.ellipse((x-13,350,x+13,376),c['skin'],INK,3)
    # head is a separate layer, subtle nod and blink independent of limbs.
    face=head(role,mood,tick%37 in (34,35), (tick//2)%3 if pose=='talk' else 0)
    angle=gesture*2.0 if pose in ('talk','think','phone') else 0
    face=face.rotate(angle,resample=Image.Resampling.BICUBIC,expand=False)
    im.alpha_composite(face,(80,-4))
    return im.resize((540,930),Image.Resampling.LANCZOS)

@lru_cache(maxsize=64)
def font(n,bold=False):return ImageFont.truetype(str(FONTS/('BeVietnamPro-SemiBold.ttf' if bold else 'BeVietnamPro-Regular.ttf')),n)
@lru_cache(maxsize=24)
def background(kind,w,h):
    im=Image.new('RGB',(w,h),'#F5F1E8');p=Pen(im,1);d=p.d
    horizon=int(h*.72)
    d.rectangle((0,0,w,horizon),fill='#E6EDF3' if kind in ('office','meeting') else '#F5EFE3')
    d.rectangle((0,horizon,w,h),fill='#D4C7B8');d.line((0,horizon,w,horizon),fill='#B7B1AC',width=max(2,w//500))
    if kind in ('office','meeting','home'):
        x=int(w*.10);y=int(h*.17);ww=int(w*.37);hh=int(h*.33)
        p.rr((x,y,x+ww,y+hh),14,'#BFD5E6','#9CB0C3',3)
        for i in range(5):
            bx=x+int(ww*(.06+i*.19));bw=int(ww*.15);by=y+int(hh*(.3+(i%3)*.15))
            d.rectangle((bx,by,bx+bw,y+hh-8),fill=['#A8C0D3','#B1C8D9','#D3E1EB'][i%3])
        d.line((x+ww//2,y,x+ww//2,y+hh),fill='#F1F5F8',width=8);d.line((x,y+hh//2,x+ww,y+hh//2),fill='#F1F5F8',width=8)
        p.rr((int(w*.74),int(h*.23),int(w*.93),int(h*.55)),10,'#F9F7F2','#BCC8CD',4)
        for j in range(3):d.line((int(w*.76),int(h*(.32+j*.09)),int(w*.91),int(h*(.32+j*.09))),fill='#BBC8D1',width=4)
    elif kind=='street':
        d.rectangle((0,0,w,horizon),fill='#DCEAF1')
        for i in range(8):
            x=int(w*i/8);bw=int(w*.105);top=int(h*(.22+(i%3)*.07))
            d.rectangle((x,top,x+bw,horizon),fill=['#BECBD6','#D2DDE5','#A8BCCB'][i%3])
            for j in range(3):
                d.rectangle((x+bw//5,top+20+j*max(35,int(h*.09)),x+bw*4//5,top+38+j*max(35,int(h*.09))),fill='#EDF4F7')
    if kind!='plain':
        x=int(w*.08);y=horizon
        p.rr((x-28,y-63,x+28,y+3),8,'#B5A08B')
        for a in (-.7,0,.7):
            p.line([(x,y-62),(x+int(a*52),y-145)],'#6F9F87',6)
            p.ellipse((x+int(a*52)-20,y-165,x+int(a*52)+23,y-115),'#83B49A',None)
    return im
def fit_text(draw,text,maxw,size,bold=True):
    while size>14:
        f=font(size,bold)
        if draw.textlength(text,font=f)<=maxw:return f
        size-=2
    return font(size,bold)
def wrap(draw,text,limit,f):
    lines=[];line=''
    for word in text.split():
        cand=(line+' '+word).strip()
        if line and draw.textlength(cand,font=f)>limit:lines.append(line);line=word
        else:line=cand
    return lines+[line] if line else lines
def safe_asset(root,name):
    if not isinstance(name,str) or not name.replace('-','').isalnum() or len(name)>80:raise ValueError('Invalid asset ID')
    root=Path(root).resolve();p=(root/(name+'.png')).resolve()
    if p.parent!=root or not p.is_file():raise ValueError('Unknown asset')
    return p
@lru_cache(maxsize=32)
def sprite(path,mtime):
    with Image.open(path) as im:return im.convert('RGBA')
@lru_cache(maxsize=48)
def scaled_actor(role,mood,pose,tick,height):
    art=actor(role,mood,pose,tick)
    return art.resize((round(height*art.width/art.height),height),Image.Resampling.BICUBIC)

def compose(scene,t,duration,frame='16:9',words=(),asset_root=None):
    w,h=FRAMES[frame];im=background(scene.get('background','office'),w,h).copy().convert('RGBA')
    d=ImageDraw.Draw(im); tick=int(t*12)
    for a in sorted(scene.get('actors',[]),key=lambda a:a.get('z',0)):
        if t<a.get('enter',0):continue
        role=a.get('role','minh');mood=a.get('mood','neutral');pose=a.get('pose','idle')
        for event in a.get('events',[]):
            if t>=event['at']:mood=event.get('mood',mood);pose=event.get('pose',pose)
        elapsed=t-a.get('enter',0);fade=min(1,elapsed/.25)
        if a.get('asset'):
            p=safe_asset(asset_root,a['asset']);art=sprite(str(p),p.stat().st_mtime_ns)
        height=int(h*a.get('height',.72))
        if not a.get('asset'):
            art=scaled_actor(role,mood,pose,tick%444,height)
        else:
            art=art.resize((round(height*art.width/art.height),height),Image.Resampling.BICUBIC)
        width=art.width
        x=int(w*a.get('x',.5));y=int(h*a.get('y',.82));dy=round(math.sin(t*3)*2)
        if pose=='walk':x+=int(w*a.get('travel',.06)*min(1,elapsed/2))
        if fade<1:
            art=art.copy();art.putalpha(art.getchannel('A').point(lambda v:round(v*fade)))
        d.ellipse((x-width*.28,y-8,x+width*.28,y+10),fill=(161,151,142,255))
        im.alpha_composite(art,(x-width//2,y-height+dy))
    camera=scene.get('camera','static')
    if camera in ('push','pull','pan_left','pan_right'):
        f=min(1,t/max(duration,.1));f=f*f*(3-2*f)
        z=1+.08*(1-f if camera=='pull' else f) if camera in ('push','pull') else 1.06
        nw,nh=round(w*z),round(h*z);im=im.resize((nw,nh),Image.Resampling.BICUBIC)
        ox=round((nw-w)*(f if camera=='pan_right' else 1-f if camera=='pan_left' else .5));oy=(nh-h)//2
        im=im.crop((ox,oy,ox+w,oy+h))
    d=ImageDraw.Draw(im)
    # deliberately restrained editorial typography, no banners covering faces.
    label=scene.get('label',''); title=scene.get('title','')
    if label:
        f=font(max(22,int(w*.018)),True); tw=d.textlength(label,font=f)
        d.rounded_rectangle((int(w*.055),int(h*.045),int(w*.055+tw+30),int(h*.045+f.size+20)),radius=12,fill='#25334D')
        d.text((int(w*.055)+15,int(h*.045)+9),label,font=f,fill='white')
    if title:
        f=fit_text(d,title,w*.89,int(min(w*.047,h*.062)))
        d.text((int(w*.055),int(h*.095)),title,font=f,fill='#222D43',stroke_width=0)
    # subtitle strip, timed from word boundary chunks (not one long scene paragraph)
    if words:
        idx=max((i for i,g in enumerate(words) if g[0]<=t),default=-1)
        if idx>=0 and t<words[idx][1]+.15:
            text=words[idx][2];f=font(max(23,int(min(w*.037,h*.044))),True)
            lines=wrap(d,text,w*.83,f);lh=int(f.size*1.25);bottom=int(h*.965);top=bottom-lh*len(lines)-25
            d.rounded_rectangle((int(w*.045),top,int(w*.955),bottom),radius=17,fill='#202B40')
            for j,line in enumerate(lines):d.text(((w-d.textlength(line,font=f))/2,top+10+j*lh),line,font=f,fill='#FFFDF7')
    return im.convert('RGB')
def captions(v):
    ws=v.get('words',[]);groups=[]
    for i in range(0,len(ws),7):
        chunk=ws[i:i+7]
        groups.append((chunk[0]['t'],chunk[-1]['t']+chunk[-1].get('d',.25),' '.join(str(x['w']) for x in chunk)))
    return groups
def validate(board):
    if board.get('frame','16:9') not in FRAMES:raise ValueError('Invalid frame')
    scenes=board.get('scenes')
    if not isinstance(scenes,list) or not 1<=len(scenes)<=20:raise ValueError('1–20 scenes required')
    for s in scenes:
        if not isinstance(s.get('voice_text'),str) or not 1<=len(s['voice_text'])<=600:raise ValueError('Invalid narration')
        if s.get('camera','static') not in ('static','push','pull','pan_left','pan_right'):raise ValueError('Invalid camera')
        if s.get('background','office') not in BACKGROUNDS:raise ValueError('Invalid background')
        if not 1<=len(s.get('actors',[]))<=5:raise ValueError('1–5 actors per scene')
        for k in ('label','title'):
            if not isinstance(s.get(k,''),str) or len(s.get(k,''))>120:raise ValueError('Invalid text')
        for a in s['actors']:
            if a.get('role','minh') not in PALETTE or a.get('mood','neutral') not in MOODS or a.get('pose','idle') not in POSES:raise ValueError('Invalid actor preset')
            for key,lo,hi in [('x',0.05,.95),('y',.4,.94),('height',.15,.80),('enter',0,30),('travel',-.25,.25)]:
                if key in a and (not isinstance(a[key],(int,float)) or not lo<=a[key]<=hi):raise ValueError('Invalid '+key)
            if len(a.get('events',[]))>20:raise ValueError('Too many events')
            for e in a.get('events',[]):
                if not isinstance(e.get('at'),(int,float)) or not 0<=e['at']<=60:raise ValueError('Invalid event time')
                if 'mood' in e and e['mood'] not in MOODS or 'pose' in e and e['pose'] not in POSES:raise ValueError('Invalid event preset')
    return board
def encode_scene(scene,v,audio,out,frame='16:9',fps=30,asset_root=None):
    w,h=FRAMES[frame];duration=float(v['duration'])+.30;n=math.ceil(duration*fps)
    groups=captions(v);out=Path(out)
    cmd=[ffmpeg_exe(),'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-i',str(audio),'-af','apad=pad_dur=0.3','-c:v','libx264','-preset','veryfast','-crf','20','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-t',str(n/fps),'-movflags','+faststart',str(out)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for i in range(n):p.stdin.write(compose(scene,i/fps,duration,frame,groups,asset_root).tobytes())
        p.stdin.close();err=p.stderr.read();rc=p.wait()
        if rc:raise RuntimeError(err.decode(errors='replace')[-1000:])
    except BaseException:
        p.kill();p.wait();raise
    return out
