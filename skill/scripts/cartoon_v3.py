"""Original flat-cartoon template: articulated clothes, faces, actors and camera.
Coordinates are normalized per output frame; no network or image model during render.
"""
from functools import lru_cache
from pathlib import Path
import math, json, subprocess, os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from ffmpeg_util import ffmpeg_exe
from cartoon_beats import bounds,ease,prop_card,resolve,PROPS
from cartoon_subtitles import timed_captions,draw_compact
from cartoon_costumes import preset_roles,draw_hat,draw_details
from cartoon_locations import LOCATIONS,location
from cartoon_story import validate_story,scene_duration
from cartoon_director import SHOTS,PRESENTATIONS,shot_at,actor_layout,panel_layout
from cartoon_set_detail import interface_panel,decorate

FONTS=Path(__file__).resolve().parents[1]/'assets/fonts'
INK='#252731'
SKIN='#FFD8BD'
PALETTE={
    'minh':{'shirt':'#70A7DD','dark':'#315F96','hair':'#34313C','skin':'#FFD8BD','pants':'#394459','outfit':'shirt'},
    'lan':{'shirt':'#E58D9B','dark':'#B85F73','hair':'#65473E','skin':'#F9CBAF','pants':'#4A4959','outfit':'cardigan'},
    'advisor':{'shirt':'#4D586E','dark':'#32394B','hair':'#292D37','skin':'#EDC3A6','pants':'#373D50','outfit':'suit'},
    'worker':{'shirt':'#82B6A1','dark':'#4B8574','hair':'#403A38','skin':'#EBC3A3','pants':'#46546A','outfit':'tee'},
}
PALETTE.update({
 'recruiter':{'shirt':'#A77B56','dark':'#76523A','hair':'#413530','skin':'#EAC29F','pants':'#51443F','outfit':'jacket','hair_style':'short'},
 'officer':{'shirt':'#668A83','dark':'#355C58','hair':'#303B3D','skin':'#E9C5A9','pants':'#344A4A','outfit':'uniform','hair_style':'short'},
 'mother':{'shirt':'#8876B5','dark':'#61528D','hair':'#514A49','skin':'#F3D1B9','pants':'#49445D','outfit':'cardigan','hair_style':'bob','glasses':True},
 'student':{'shirt':'#D4A65B','dark':'#9C7339','hair':'#372F35','skin':'#F8D5BC','pants':'#414C60','outfit':'hoodie','hair_style':'short'},
 'clerk':{'shirt':'#D9E2EB','dark':'#7790A8','hair':'#373139','skin':'#F2C7AB','pants':'#455467','outfit':'shirt','glasses':True},
 'doctor':{'shirt':'#F5F5F1','dark':'#9CAEB7','hair':'#53433A','skin':'#F5D0B4','pants':'#4C6371','outfit':'coat','hair_style':'bob'},
})
PALETTE.update(preset_roles())
MOODS=('neutral','happy','worried','sad','thinking','surprised','angry','determined')
POSES=('idle','talk','phone','think','point','document','give','walk','stop','receive','wave','reach','hands_up','carry','type')
BACKGROUNDS=('office','home','street','meeting','plain')+LOCATIONS
FRAMES={'16:9':(1920,1080),'9:16':(1080,1920),'4:5':(1080,1350)}
def curve(p0,p1,p2,p3,n=48):
    return [((1-t)**3*p0[0]+3*(1-t)**2*t*p1[0]+3*(1-t)*t*t*p2[0]+t**3*p3[0],
             (1-t)**3*p0[1]+3*(1-t)**2*t*p1[1]+3*(1-t)*t*t*p2[1]+t**3*p3[1]) for t in (i/n for i in range(n+1))]
def smooth(points):
    out=[points[0]]
    for i in range(1,len(points)-2,3):
        out.extend(curve(points[i-1],*points[i:i+3])[1:])
    if (len(points)-1)%3:out.extend(points[-((len(points)-1)%3):])
    return out
class Pen:
    def __init__(self,im,s=4):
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

@lru_cache(maxsize=12)
def head(role,mood,blink,mouth):
    c=PALETTE[role];im=Image.new('RGBA',(1120,1020));p=Pen(im)
    if role=='lan' or c.get('hair_style')=='bob':
        # A single bob silhouette. The face boundary is the hairline;
        # no second crown contour drawn over the same hair mass.
        outline(p,[(30,126),(22,64),(48,19),(101,12),(147,-1),(213,13),(239,55),
                   (257,91),(250,151),(247,188),(245,225),(216,246),(188,240),
                   (173,238),(159,232),(140,232),(114,240),(82,243),(56,229),
                   (35,215),(29,168),(30,126)],c['hair'],5)
        outline(p,[(48,121),(87,122),(143,86),(169,52),(176,80),(201,109),(226,117),
                   (231,147),(228,178),(211,198),(194,220),(166,229),(140,229),
                   (109,229),(80,216),(65,195),(51,178),(42,149),(48,121)],c['skin'],4.5)
        # Small loose sweep at the side part, not a helmet-like outline.
        p.line(curve((55,88),(68,60),(112,41),(151,32)), '#896454',3)
        p.line(curve((185,36),(200,47),(214,63),(220,82)), '#896454',2.5)
    else:
        p.ellipse((27,111,65,162),c['skin']);p.ellipse((215,111,251,162),c['skin'])
        outline(p,[(44,106),(36,49),(80,24),(139,23),(200,22),(239,53),(236,114),(243,177),(205,220),(140,228),(75,224),(34,182),(44,106)],c['skin'],5)
        if c.get('hair_style')=='short':
            outline(p,[(43,119),(28,75),(40,27),(99,22),(165,6),(226,22),(241,67),(246,94),(238,111),(231,122),(221,90),(204,78),(189,69),(140,88),(92,83),(62,100),(55,120),(47,123),(43,119)],c['hair'],5)
        else: outline(p,[(43,119),(24,80),(42,37),(74,28),(87,10),(146,13),(175,25),(220,17),(245,48),(240,100),(237,122),(229,134),(221,111),(221,87),(206,68),(200,65),(179,88),(148,91),(124,73),(97,93),(68,95),(53,108),(50,119),(46,122),(43,119)],c['hair'],5)
    # brows and eyes; one eyebrow path per side, no overlaps
    worried=mood in ('worried','sad','thinking')
    stern=mood in ('angry','determined')
    for i,x in enumerate((104,178)):
        if worried:
            dy=1 if i==0 else -1;p.line(curve((x-15,110+dy*6),(x-6,104+dy*3),(x+5,104-dy*3),(x+14,110-dy*6)),INK,5)
        elif stern:
            p.line([(x-15,102 if i==0 else 112),(x+15,112 if i==0 else 102)],INK,6)
        else:p.line(curve((x-15,108),(x-7,99),(x+7,99),(x+15,108)),INK,5)
        if blink or mood=='happy' and mouth==2:p.line(curve((x-9,130),(x-4,121),(x+4,121),(x+9,130)),INK,5)
        else:
            p.ellipse((x-7,120,x+7,137),INK,None)
    if c.get('glasses'):
        for x in (104,178):p.rr((x-25,113,x+25,143),9,None,INK,3)
        p.line([(129,126),(153,126)],INK,3)
    if mouth or mood=='surprised':
        p.ellipse((128,159,154,184 if mouth==2 or mood=='surprised' else 174),'#532F3B',INK,3)
        if mouth==2:p.ellipse((134,172,148,180),'#EF8F99',None)
    elif mood in ('sad','worried','angry'):p.line(curve((127,177),(134,161),(147,161),(156,175)),INK,4)
    elif mood=='thinking':p.line([(129,173),(151,169)],INK,4)
    else:p.line(curve((125,164),(132,181),(147,181),(157,164)),INK,4)
    if c.get("hat"):draw_hat(p,c["hat"],curve)
    return im

MOTION_FPS=60
def blend_pt(a,b,f):return tuple(x+(y-x)*f for x,y in zip(a,b))
def smoothstep(f):
    f=max(0.,min(1.,f));return f*f*(3-2*f)
def arm_joints(pose,side,t):
    swing=math.sin(t*math.pi*2);gesture=math.sin(t*3.6)
    elbow=(180+side*83,343);hand=(180+side*72,411)
    if pose=='walk':elbow=(elbow[0]+side*swing*18,337);hand=(hand[0]+side*swing*30,395)
    if side==1 and pose in ('talk','point','stop','give'):
        elbow=(263,337+gesture*7)
        hand=(304,288+gesture*13) if pose!='give' else (321,350+gesture*9)
        if pose=='stop':hand=(285,264+gesture*9)
    if side==1 and pose in ('phone','think'):
        elbow=(267,337);hand=(237,209+gesture*5) if pose=='phone' else (211,232+gesture*3)
    if pose=='document':
        elbow=(180+side*91,339);hand=(180+side*43,365+gesture*3)
    if pose in ('receive','reach','carry'):
        elbow=(180+side*86,345);hand=(180+side*(130 if pose=='reach' else 48 if pose=='carry' else 112),350+gesture*6)
    if pose=='wave' and side==1:elbow=(266,312);hand=(292+gesture*12,246)
    if pose=='hands_up':elbow=(180+side*95,310);hand=(180+side*108,236+gesture*4)
    if pose=='type':elbow=(180+side*90,350);hand=(180+side*50,393+gesture*4*side)
    return elbow,hand

@lru_cache(maxsize=24)
def actor(role,mood,pose,tick,height=930,from_pose=None,blend=1.):
    c=PALETTE[role];im=Image.new('RGBA',(1440,2480));p=Pen(im)
    t=tick/MOTION_FPS; swing=math.sin(t*math.pi*2); walk=(1. if pose=='walk' else 0.)*blend+(1. if from_pose=='walk' else 0.)*(1-blend); gesture=math.sin(t*3.6)
    # Legs and shoes, articulated as thick clean shapes with consistent outline.
    for side in (-1,1):
        hip=(180+side*29,425);knee=(180+side*35+(swing*19*side*walk),510)
        foot=(180+side*45+(swing*34*side*walk),584-(max(0,swing*side)*15*walk))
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
    elif c['outfit'] in ('tee','hoodie'):
        p.line(curve((158,245),(162,278),(198,278),(204,245)),INK,4)
        if c['outfit']=='hoodie':
            p.line([(158,260),(160,312)],c['dark'],3);p.line([(202,260),(199,312)],c['dark'],3)
            p.rr((144,378,216,416),10,c['dark'],INK,2)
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
    if c['outfit']=='uniform':
        for x in (126,220):p.rr((x-10,260,x+10,270),3,'#D1C18A',INK,2)
        p.rr((204,292,231,303),2,'#DCE4DB',INK,2)
    if c['outfit'] in ('jacket','coat'):p.line([(180,275),(180,439)],c['dark'],5)
    p.line([(125,431),(235,431)],c['dark'],3)
    # Arms: individual upper arm / forearm / hand; sleeves and cuffs.
    for side in (-1,1):
        sh=(180+side*66,273)
        elbow,hand=arm_joints(pose,side,t)
        if from_pose and blend<1:
            old_elbow,old_hand=arm_joints(from_pose,side,t)
            elbow=blend_pt(old_elbow,elbow,blend);hand=blend_pt(old_hand,hand,blend)
        sleeve=c['shirt']
        p.tube([sh,elbow],sleeve,31,4)
        p.tube([elbow,hand],sleeve,26,4)
        p.ellipse((hand[0]-17,hand[1]-15,hand[0]+17,hand[1]+17),c['skin'],INK,4)
        if pose=='phone' and side==1 and blend>=.65:
            x,y=hand;p.rr((x-13,y-34,x+17,y+18),6,'#303746',INK,3);p.rr((x-8,y-29,x+12,y+10),3,'#C1E1F0');p.ellipse((x,y+12,x+4,y+16),'#FFF',None)
        if pose=='point' and side==1 and blend>=.65:
            x,y=hand;p.tube([(x+7,y-7),(x+35,y-24)],c['skin'],9,3)
    if pose=='document' and blend>=.65:
        p.path([(139,323),(220,320),(227,399),(145,405)],'#FFFDF7',INK,4)
        for yy in (340,352,364,376):p.line([(153,yy),(211,yy-3)],'#A5B5C6',3)
        for x in (137,223):p.ellipse((x-13,350,x+13,376),c['skin'],INK,3)
    draw_details(p,c)
    # head is a separate layer, subtle nod and blink independent of limbs.
    blink=(t%3.1)>2.97
    mouth=int((math.sin(t*math.pi*7)+1)*1.49) if pose=='talk' else 0
    face=head(role,mood,blink,mouth)
    tilt=lambda p: gesture*2.0 if p in ('talk','think','phone') else 0.
    angle=tilt(pose)*blend+tilt(from_pose)*(1-blend)
    face=face.rotate(angle,resample=Image.Resampling.BICUBIC,expand=False)
    im.alpha_composite(face,(160,-8))
    return im.resize((round(height*360/620),height),Image.Resampling.LANCZOS)

@lru_cache(maxsize=64)
def font(n,bold=False):return ImageFont.truetype(str(FONTS/('BeVietnamPro-SemiBold.ttf' if bold else 'BeVietnamPro-Regular.ttf')),n)
@lru_cache(maxsize=24)
def background(kind,w,h):
    if kind in LOCATIONS:return location(kind,w,h)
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
    return decorate(im,kind)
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
@lru_cache(maxsize=8)
def scaled_actor(role,mood,pose,tick,height,from_pose=None,blend=1.):
    return actor(role,mood,pose,tick,height,from_pose,blend)

@lru_cache(maxsize=32)
def cached_prop(kind,text,w,h,mode="card"):
    return prop_card(kind,text,w,h,font,mode)

@lru_cache(maxsize=32)
def cached_panel(kind,title,rows,w,h):
    return interface_panel(kind,title,rows,w,h,font)
def compose(scene,t,duration,frame='16:9',words=(),asset_root=None):
    w,h=FRAMES[frame];_,top,_,bottom=bounds(w,h)
    adaptive=scene.get('layout_policy')=='adaptive';portrait=h>w
    if adaptive and portrait:top=round(h*.13);bottom=round(h*.76)
    sh=bottom-top
    shot,visible_beats=shot_at(scene,t,portrait) if adaptive else ('legacy',[])
    im=Image.new('RGB',(w,h),'#FAF8F2')
    bg=scene.get('background','office');prev=bg;bg_at=-1.
    for event in scene.get('background_events',[]):
        if t>=event.get('at',0):prev=bg;bg=event['background'];bg_at=event.get('at',0)
    def shot_background(name):
        # Backgrounds are authored in landscape coordinates; crop rather than stretch.
        if adaptive and portrait:
            bh=int(sh*.50) if shot=='split' else sh
            bw=max(w,round(bh*1.75))
            art=background(name,bw,bh)
            left=(bw-w)//2
            art=art.crop((left,0,left+w,bh))
            if shot=='split':
                result=Image.new('RGB',(w,sh),'#E6E9E8');result.paste(art,(0,0))
                ImageDraw.Draw(result).line((0,bh-1,w,bh-1),fill='#AEBABF',width=3)
                return result
            return art
        return background(name,w,sh)
    stage=shot_background(bg).copy()
    if prev!=bg and t-bg_at<.35:stage=Image.blend(shot_background(prev),stage,smoothstep((t-bg_at)/.35))
    stage=stage.convert('RGBA')
    tick=round(t*MOTION_FPS);d=ImageDraw.Draw(stage)
    visible_actors=sorted([a for a in scene.get('actors',[]) if t>=a.get('enter',0)],key=lambda a:a.get('z',0))
    for ai,a in enumerate(visible_actors):
        if adaptive and shot=='detail':continue
        enter=a.get('enter',0)
        if t<enter:continue
        role=a.get('role','minh');mood=a.get('mood','neutral');pose=a.get('pose','idle')
        xnorm=a.get('x',.5);hn=a.get('height',.72)
        from_pose=None;blend=1.; facing=a.get('facing','right'); walk_start=enter if pose=='walk' else None; walk_distance=0.
        for event in a.get('events',[]):
            if t>=event.get('at',0):
                mood=event.get('mood',mood)
                next_pose=event.get('pose',pose)
                if next_pose!=pose:
                    at=event.get('at',0)
                    if pose=='walk' and walk_start is not None:
                        walk_distance+=a.get('travel',.06)*min(1,max(0,at-walk_start)/2);walk_start=None
                    if next_pose=='walk':walk_start=at
                    from_pose=pose;pose=next_pose;blend=smoothstep((t-at)/.38)
                facing=event.get('facing',facing)
                f=ease((t-event.get('at',0))/.45)
                xnorm+=(event.get('x',xnorm)-xnorm)*f
                hn+=(event.get('height',hn)-hn)*f
        elapsed=t-enter
        placement=actor_layout(shot,ai,len(visible_actors),portrait) if adaptive else None
        height=min(int(sh*.93),int(h*hn))
        if placement:height=min(int(sh*.93),int(sh*placement[1]))
        if a.get('asset'):
            p=safe_asset(asset_root,a['asset']);art=sprite(str(p),p.stat().st_mtime_ns)
            height=min(height,int(w*.43*art.height/art.width),art.height)
            art=art.resize((round(height*art.width/art.height),height),Image.Resampling.LANCZOS)
        else:
            height=min(height,int(w*.45*620/360))
            art=scaled_actor(role,mood,pose,tick,height,from_pose,blend)
        closeup=adaptive and shot=='reaction' and len(visible_actors)==1 and not a.get('asset')
        if closeup:
            target=min(int(w*.86*620/360),int(sh*1.8));art=scaled_actor(role,mood,pose,tick,target,from_pose,blend)
            art=art.crop((0,0,art.width,int(art.height*.56)));height=art.height
        if facing=='left':art=ImageOps.mirror(art)
        aw=art.width
        if walk_start is not None:walk_distance+=a.get('travel',.06)*min(1,max(0,t-walk_start)/2)
        x=int(w*((placement[0] if placement else xnorm)+walk_distance))
        x=max(aw//2+8,min(w-aw//2-8,x))
        y=min(sh-13,max(height+5,int(h*a.get('y',.82))-top))
        if placement:y=min(sh-8,max(height+3,int(sh*placement[2])))
        f=ease(elapsed/.36)
        # Ground the visible shoes rather than the padded sprite canvas.
        foot=art.getbbox()[3] if not closeup and art.getbbox() else art.height
        if f<1:
            art=art.copy();art.putalpha(art.getchannel('A').point(lambda v:round(v*f)))
        stage.alpha_composite(art,(x-aw//2,y-foot))
    # Show a different illustrated object at each semantic beat.
    active={}
    for b in scene.get('beats',[]):
        if t>=b.get('at',0):active[b.get('track','main')]=b
    for bi,b in enumerate(visible_beats if adaptive else active.values()):
        age=t-b.get('at',0)
        if age<=b.get('hold',5):
            f=ease(age/.36);cw=int(min(w*b.get('width',.30),sh*.65));ch=int(cw*.86)
            x=int(w*b.get('x',.78)-cw/2);y=int(sh*b.get('y',.48)-ch/2+sh*.05*(1-f))
            x=max(6,min(w-cw-6,x));y=max(6,min(sh-ch-6,y))
            if adaptive and not (shot=='wide' and b.get('presentation')=='object'):
                x,y,cw,ch=panel_layout(shot,bi,len(visible_beats),w,sh,portrait)
            mode=b.get('mode','card')
            if adaptive:
                # Floating cutaways get a surface. A scene-integrated asset can explicitly use object.
                mode='object' if b.get('presentation')=='object' and shot=='wide' else 'card'
            card=cached_panel(b['prop'],b.get('text',''),tuple(b['rows']),cw,ch) if b.get('rows') else cached_prop(b['prop'],b.get('text',''),cw,ch,mode)
            if f<1:
                card=card.copy();card.putalpha(card.getchannel('A').point(lambda v:round(v*f)))
            stage.alpha_composite(card,(x,y))
    camera=scene.get('camera','static')
    if adaptive and shot in ('split','detail'):camera='static'
    if camera in ('push','pull','pan_left','pan_right'):
        f=min(1,t/max(duration,.1));f=f*f*(3-2*f)
        z=1+.05*(1-f if camera=='pull' else f) if camera in ('push','pull') else 1.04
        nw,nh=round(w*z),round(sh*z);stage=stage.resize((nw,nh),Image.Resampling.BICUBIC)
        ox=round((nw-w)*(f if camera=='pan_right' else 1-f if camera=='pan_left' else .5));oy=(nh-sh)//2
        stage=stage.crop((ox,oy,ox+w,oy+sh))
    # Hard clipping: actor, props and camera cannot paint over the typography bands.
    im.paste(stage.convert('RGB'),(0,top));d=ImageDraw.Draw(im)
    label=scene.get('label','');title=scene.get('title','')
    if label:
        f=fit_text(d,label,w*.87,int(min(w*.025,h*.029)))
        tw=d.textlength(label,font=f);x=int(w*.045);y=int(h*.022)
        d.rounded_rectangle((x,y,x+tw+20,y+f.size+12),radius=9,fill='#25334D')
        d.text((x+10,y+5),label,font=f,fill='white')
    if title:
        f=fit_text(d,title,w*.91,int(min(w*.044,h*.052)))
        if adaptive and portrait:
            f=font(int(w*.048),True);lines=wrap(d,title,w*.83,f)
            if len(lines)>2:f=fit_text(d,title,w*.83,int(w*.045));lines=[title]
            for j,line in enumerate(lines):d.text((int(w*.045),int(h*.064)+j*int(f.size*1.17)),line,font=f,fill='#222D43')
        else:d.text((int(w*.045),int(h*.118)),title,font=f,fill='#222D43',anchor='lm')
    d.line((0,top-1,w,top-1),fill='#DBDFE1',width=2)
    d.line((0,bottom,w,bottom),fill='#DBDFE1',width=2)
    if words:
        draw_compact(im,words,t,font,center_x=w*(.46 if portrait else .5),bottom=int(h*(.84 if portrait else .96)),max_w=int(w*(.76 if portrait else .86)),size=int(min(w*.046,h*.052)),max_h=int(h*.13),style=scene.get('subtitle_style','compact'))
    if scene.get("phase")=="lesson" and duration-t<.55:
        im=Image.blend(im,Image.new("RGB",(w,h),"#FAF8F2"),smoothstep(1-(duration-t)/.55))
    return im

def captions(v,keywords=()):
    return timed_captions(v,keywords=keywords)

def validate(board):
    if board.get('fps',60) not in (30,60):raise ValueError('FPS must be 30 or 60')
    if board.get('frame','auto') not in (*FRAMES,'auto'):raise ValueError('Invalid frame')
    scenes=board.get('scenes')
    if not isinstance(scenes,list) or not 1<=len(scenes)<=20:raise ValueError('1–20 scenes required')
    for s in scenes:
        if not isinstance(s.get('voice_text'),str) or not 1<=len(s['voice_text'])<=600:raise ValueError('Invalid narration')
        if s.get('subtitle_style','compact') not in ('compact','outline'):raise ValueError('Invalid subtitle style')
        if s.get('shot','auto') not in SHOTS:raise ValueError('Invalid shot')
        if s.get('camera','static') not in ('static','push','pull','pan_left','pan_right'):raise ValueError('Invalid camera')
        if s.get('background','office') not in BACKGROUNDS:raise ValueError('Invalid background')
        if not isinstance(s.get('background_events',[]),list) or len(s.get('background_events',[]))>12:raise ValueError('Invalid background events')
        for e in s.get('background_events',[]):
            if e.get('background') not in BACKGROUNDS or (not e.get('cue') and (not isinstance(e.get('at'),(int,float)) or not 0<=e['at']<=60)):raise ValueError('Invalid background event')
        if not 1<=len(s.get('actors',[]))<=5:raise ValueError('1–5 actors per scene')
        for k in ('label','title'):
            if not isinstance(s.get(k,''),str) or len(s.get(k,''))>120:raise ValueError('Invalid text')
        for a in s['actors']:
            if a.get('role','minh') not in PALETTE or a.get('mood','neutral') not in MOODS or a.get('pose','idle') not in POSES:raise ValueError('Invalid actor preset')
            for key,lo,hi in [('x',0.05,.95),('y',.4,.94),('height',.15,.80),('enter',0,30),('travel',-.25,.25)]:
                if key in a and (not isinstance(a[key],(int,float)) or not lo<=a[key]<=hi):raise ValueError('Invalid '+key)
            if a.get('facing','right') not in ('left','right'):raise ValueError('Invalid facing')
            if len(a.get('events',[]))>20:raise ValueError('Too many events')
            for e in a.get('events',[]):
                if not e.get('cue') and (not isinstance(e.get('at'),(int,float)) or not 0<=e['at']<=60):raise ValueError('Invalid event time')
                if 'mood' in e and e['mood'] not in MOODS or 'pose' in e and e['pose'] not in POSES:raise ValueError('Invalid event preset')
                if e.get('facing','right') not in ('left','right'):raise ValueError('Invalid event facing')
                for key,lo,hi in [('x',.05,.95),('height',.15,.80)]:
                    if key in e and (not isinstance(e[key],(int,float)) or not lo<=e[key]<=hi):raise ValueError('Invalid event '+key)
        if not isinstance(s.get('beats',[]),list) or len(s.get('beats',[]))>30:raise ValueError('Invalid beats')
        if not isinstance(s.get('keywords',[]),list) or any(not isinstance(k,str) for k in s.get('keywords',[])):raise ValueError('Invalid keywords')
        for b in s.get('beats',[]):
            if b.get('prop') not in PROPS or not isinstance(b.get('text',''),str) or len(b.get('text',''))>60:raise ValueError('Invalid beat')
            if not b.get('cue') and (not isinstance(b.get('at'),(int,float)) or not 0<=b['at']<=60):raise ValueError('Invalid beat time')
            if b.get('presentation','auto') not in PRESENTATIONS:raise ValueError('Invalid presentation')
            if b.get('mode','card') not in ('card','object'):raise ValueError('Invalid beat mode')
            if not isinstance(b.get('track','main'),str) or len(b.get('track','main'))>40:raise ValueError('Invalid beat track')
            if not .08<=b.get('width',.30)<=.45:raise ValueError('Invalid beat width')
            for key in ('x','y'):
                if key in b and not .05<=b[key]<=.95:raise ValueError('Invalid beat position')
        if not .3<=s.get('tail',.65)<=4:raise ValueError('Invalid scene tail')
        for b in s.get('beats',[]):
            if 'rows' in b and (not isinstance(b['rows'],list) or not 1<=len(b['rows'])<=4 or any(not isinstance(r,str) or len(r)>80 for r in b['rows'])):raise ValueError('Invalid panel rows')
    validate_story(board)
    return board
def encode_scene(scene,v,audio,out,frame='16:9',fps=60,asset_root=None):
    if fps not in (30,60):raise ValueError('FPS must be 30 or 60')
    w,h=FRAMES[frame];duration=scene_duration(scene,v,audio);n=math.ceil(duration*fps)
    scene=resolve(scene,v);groups=captions(v,scene.get('keywords',[]));out=Path(out)
    cmd=[ffmpeg_exe(),'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-i',str(audio),'-af','apad','-c:v','libx264','-preset','veryfast','-crf','16','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-t',str(n/fps),'-movflags','+faststart',str(out)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for i in range(n):p.stdin.write(compose(scene,i/fps,duration,frame,groups,asset_root).tobytes())
        p.stdin.close();err=p.stderr.read();rc=p.wait()
        if rc:raise RuntimeError(err.decode(errors='replace')[-1000:])
    except BaseException:
        p.kill();p.wait();raise
    return out
