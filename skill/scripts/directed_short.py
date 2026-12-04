"""Hand-directed portrait story renderer. Uses the V3.5 character rig and original shot assets.
The editorial storyboard controls scene-specific framing; does not replace the automatic engine.
"""
import json, math, subprocess, sys
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageOps, ImageFilter
from cartoon_v3 import actor,font,cached_prop,cached_panel, captions
from cartoon_beats import cue_time
from cartoon_story import scene_duration
from cartoon_director import output_plan
from cartoon_mux import join_clips
from cartoon_subtitles import draw_compact
from ffmpeg_util import ffmpeg_exe
W,H=1080,1920
FPS=60
INK='#202C3A'
def ease(x):x=max(0,min(1,x));return x*x*(3-2*x)
def textfit(d,s,width,size,bold=True):
    while size>20:
        f=font(size,bold)
        if d.textlength(s,font=f)<=width:return f
        size-=2
    return font(size,bold)
def wrapped(d,s,width,size,bold=True):
    f=font(size,bold);lines=[];line=''
    for w in s.split():
        v=(line+' '+w).strip()
        if line and d.textlength(v,font=f)>width:lines.append(line);line=w
        else:line=v
    if line:lines.append(line)
    return f,lines
def title(d,s,x,y,width,size=54,fill=INK):
    f,lines=wrapped(d,s,width,size)
    for i,line in enumerate(lines):d.text((x,y+i*int(size*1.20)),line,font=f,fill=fill)
def rr(d,b,r,fill,outline=None,width=3):d.rounded_rectangle(b,radius=r,fill=fill,outline=outline,width=width)
def line(d,p,c,w=4):d.line(p,fill=c,width=w,joint='curve')
def rect(d,b,c,o=None,w=3):d.rectangle(b,fill=c,outline=o,width=w)
def ell(d,b,c,o=None,w=3):d.ellipse(b,fill=c,outline=o,width=w)
def window(d,x,y,w,h,night=False):
    rr(d,(x,y,x+w,y+h),12,'#8BA5B6' if not night else '#344A65','#6E8290',6)
    for i in range(5):
        bx=x+15+i*w/5;bh=h*(.18+(i%3)*.13)
        rect(d,(bx,y+h-bh,bx+w*.14,y+h-9),'#A6BFC6' if not night else '#243A52')
        for k in range(2):rect(d,(bx+7,y+h-bh+12+k*26,bx+18,y+h-bh+22+k*26),'#EAD9A6')
    line(d,[(x+w/2,y),(x+w/2,y+h)],'#E5E9E4',8);line(d,[(x,y+h/2),(x+w,y+h/2)],'#E5E9E4',8)
def plant(d,x,y,scale=1):
    s=scale;rr(d,(x-45*s,y-90*s,x+45*s,y),10,'#B98965','#826D5A',4)
    for dx,dy in [(-65,-180),(-25,-235),(48,-210),(72,-155)]:
        line(d,[(x,y-85*s),(x+dx*s,y+dy*s)],'#5C8471',7)
        ell(d,(x+(dx-22)*s,y+(dy-28)*s,x+(dx+25)*s,y+(dy+24)*s),'#83AB91')
def monitor(d,x,y,w,h):
    rr(d,(x,y,x+w,y+h),12,'#3A4E60','#233846',5)
    rr(d,(x+13,y+13,x+w-13,y+h-25),7,'#A9C8D3')
    for i in range(4):rr(d,(x+28,y+35+i*23,x+w*(.62+.07*(i%2)),y+48+i*23),4,'#D5E6E8')
    rect(d,(x+w*.45,y+h,x+w*.55,y+h+45),'#43586A');rr(d,(x+w*.24,y+h+43,x+w*.76,y+h+55),6,'#43586A')
@lru_cache(maxsize=12)
def scenery(name):
    palettes={'bedroom':('#D1C1B4','#BA9E87'),'recruitment':('#DCE0D9','#B9AC97'),'transport':('#A8CED9','#778A92'),'workroom':('#8198A7','#596F7D'),'support':('#DFE5E0','#AFBEB4'),'doorway':('#ECDDC5','#BB9E82'),'living':('#E4D8C8','#C4AA91'),'bank':('#D5E2E7','#A8B9C0'),'street_cafe':('#E9D9C3','#BCAB95'),'ending':('#233E4B','#233E4B')}
    wall,floor=palettes[name];im=Image.new('RGB',(W,H),wall);d=ImageDraw.Draw(im)
    # compositional shading, architectural depth and a different anchor for each setting
    if name=='ending':
        for i in range(18):
            c=(34+i,58+i,70+i)
            rect(d,(0,i*H/18,W,(i+1)*H/18),c)
        ell(d,(240,280,840,880),'#3B5963');return im
    rect(d,(0,1100,W,H),floor)
    for i in range(-2,9):line(d,[(540+(i*170-540)*.20,1100),(i*170,1920)],'#9F9F95' if name!='workroom' else '#718591',3)
    for y in (1210,1390,1640):line(d,[(0,y),(1080,y)],'#A4A497' if name!='workroom' else '#718591',3)
    rect(d,(0,1080,W,1110),'#A39A90')
    if name=='bedroom':
        window(d,75,310,445,490,True)
        for x in (40,490):
            rr(d,(x,265,x+85,850),13,'#AA8D89','#90716F')
            for i in range(3):line(d,[(x+18+i*20,285),(x+18+i*20,830)],'#C3A39B',4)
        rr(d,(600,690,1050,1090),20,'#98765F','#705A4E',5)
        rr(d,(580,820,1040,1030),30,'#F0E6D6','#BCA99A',4)
        rr(d,(590,792,750,894),24,'#F9F2DF','#C3B7A7')
        rr(d,(740,842,1040,1040),20,'#81A0AC')
        for y in (888,934,980):line(d,[(760,y),(1020,y)],'#A9C1C7',4)
        rr(d,(64,910,244,1096),12,'#B09174','#7D6B59',5)
        for y in (970,1035):line(d,[(90,y),(216,y)],'#846C58',3)
        line(d,[(152,910),(152,821)],'#655B52',8)
        d.polygon([(95,824),(210,824),(187,751),(121,751)],fill='#E8CA8D',outline='#B49765',width=4)
    elif name=='transport':
        rect(d,(0,0,W,1000),'#ACCED8')
        for i in range(7):
            x=i*170-20;y=590+(i%3)*75
            rect(d,(x,y,x+140,1050),'#92AFB7')
            for j in range(3):rect(d,(x+25,y+35+j*60,x+100,y+66+j*60),'#CADCDA')
        rect(d,(0,1060,W,H),'#788A91')
        for x in (-40,260,560,860):rect(d,(x,1510,x+160,1530),'#EAE1C0')
        rr(d,(275,655,1115,1180),64,'#E2D8C2','#657A83',8)
        for i in range(4):rr(d,(320+i*184,714,475+i*184,934),16,'#6B91A5','#4E7183',5)
        rect(d,(280,994,1080,1030),'#B77D51')
        for x in (440,906):
            ell(d,(x-75,1090,x+75,1240),'#3A4853','#273844',5);ell(d,(x-38,1127,x+38,1203),'#A6B7BA')
        plant(d,100,1060,.9)
    elif name=='workroom':
        rect(d,(0,0,W,1100),'#7F96A5')
        for x in (75,430,785):
            rr(d,(x,340,x+240,660),8,'#526C7C','#3C5363',6)
            for j in range(4):line(d,[(x+30+j*60,350),(x+30+j*60,650)],'#A0B2B8',9)
        for x in (20,370,720):
            monitor(d,x+25,775,280,192)
            rect(d,(x,1010,x+320,1050),'#A3A49A','#63757B')
            rect(d,(x+25,1050,x+52,1230),'#687A83');rect(d,(x+265,1050,x+292,1230),'#687A83')
        for x in (170,620):rr(d,(x,175,x+270,208),10,'#D0DFE0')
        # cold vignette from a real shaded layer, without covering text
        sh=Image.new('RGBA',(W,H));sd=ImageDraw.Draw(sh);rect(sd,(0,0,W,110),'#637C8B');im=Image.alpha_composite(im.convert('RGBA'),sh).convert('RGB')
    elif name=='doorway':
        rect(d,(80,230,710,1120),'#B18D6D','#806A55',9)
        rect(d,(115,260,675,1110),'#C6A27E','#8F7257',5)
        for y in (325,735):rr(d,(155,y,625,y+295),10,'#BA9572','#997657',5)
        ell(d,(585,720,623,758),'#E3C58F','#8C785B',4)
        rect(d,(725,230,1030,1120),'#D7C3A9')
        for i in range(5):line(d,[(755,320+i*120),(1005,320+i*120)],'#C0AE95',3)
        rr(d,(748,422,955,592),14,'#F4EEE2','#A7A095',4)
        line(d,[(780,470),(924,470)],'#A6ADA4',5)
        rr(d,(285,1160,660,1250),16,'#9D8170')
        for i in range(8):line(d,[(305+i*44,1175),(305+i*44,1235)],'#B49C86',3)
        plant(d,950,1130,.85)
    elif name=='bank':
        rect(d,(0,0,W,245),'#35546D')
        d.text((540,145),'NGÂN HÀNG',font=font(57,True),fill='#F8FAFC',anchor='mm')
        for x in (80,570):
            rr(d,(x,330,x+420,940),20,'#E3F1F3','#98AEB9',6)
            rect(d,(x+10,730,x+410,940),'#D0DEE4')
            rr(d,(x+140,365,x+280,430),10,'#4F718B')
            d.text((x+210,395),'QUẦY',font=font(28,True),fill='white',anchor='mm')
            monitor(d,x+40,535,215,150)
        rr(d,(30,940,1050,1100),18,'#C1D0D8','#8CA0AE',5)
        rect(d,(30,1010,1050,1100),'#A9BCC8')
        plant(d,970,1160,.7)
    elif name=='street_cafe':
        rect(d,(0,0,W,270),'#80695C')
        for x in range(0,1080,180):rect(d,(x,190,x+92,270),'#E2BA87')
        window(d,65,340,960,420)
        rr(d,(75,875,1000,1080),18,'#B68F6A','#826B55',5)
        for x in (120,410,700):
            rr(d,(x,805,x+115,885),10,'#F1E6D6','#B9AD9D')
            ell(d,(x+80,819,x+141,867),'#DFE4E0','#A39F94')
        plant(d,970,1160,.9)
    elif name=='living':
        window(d,650,270,350,470)
        rr(d,(75,785,840,1130),50,'#8DAEA5','#6C9187',5)
        rr(d,(105,728,800,980),45,'#A3C0B3','#759C8F',4)
        for x in (140,435):rr(d,(x,804,x+235,990),24,'#D2C49C','#B1A582')
        rr(d,(290,1085,870,1170),20,'#A68362','#785E4B')
        for x in (320,810):rect(d,(x,1170,x+25,1270),'#856B54')
        plant(d,960,1130,1.1)
    else:
        window(d,65,300,440,400)
        rr(d,(650,300,1015,650),16,'#F7F5EA','#A4B2AD',5)
        for j in range(4):line(d,[(700,380+j*62),(960,380+j*62)],'#B0BEB6',6)
        rr(d,(80,895,1000,1100),20,'#B69C7C','#927D66',5)
        monitor(d,730,660,240,175)
        for x in (145,210,275):rr(d,(x,835,x+48,895),6,'#88A19B','#667D78')
        plant(d,1000,1130,.7)
        if name=='support':
            rr(d,(650,300,1015,650),16,'#EEF2EB','#9DADA4',5)
            d.text((832,346),'TIẾP NHẬN TIN BÁO',font=font(28,True),fill='#527568',anchor='mm')
            for j in range(3):
                ell(d,(690,405+j*66,724,439+j*66),'#8AA89A')
                line(d,[(743,422+j*66),(973,422+j*66)],'#A9BEB0',5)
        else:
            rr(d,(650,300,1015,650),16,'#F6F0E3','#B8A78D',5)
            d.text((832,349),'TUYỂN DỤNG',font=font(33,True),fill='#927250',anchor='mm')
            for j in range(3):line(d,[(700,420+j*62),(967,420+j*62)],'#C3B49D',5)
    if name=='bedroom':
        # Warm lamp glow against a cool night window.
        light=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(light)
        ld.ellipse((0,620,365,1150),fill=(255,218,157,48))
        im=Image.alpha_composite(im.convert('RGBA'),light.filter(ImageFilter.GaussianBlur(90))).convert('RGB')
    if name=='doorway':
        d=ImageDraw.Draw(im);rr(d,(760,690,960,910),14,'#D2BCA4','#A98E77',4)
        for j in range(4):line(d,[(785,737+j*40),(935,737+j*40)],'#AF9379',3)
    if name=='workroom':
        light=Image.new('RGBA',(W,H));ld=ImageDraw.Draw(light)
        for x in (160,580,990):ld.ellipse((x-190,190,x+190,1000),fill=(201,229,240,32))
        im=Image.alpha_composite(im.convert('RGBA'),light.filter(ImageFilter.GaussianBlur(70))).convert('RGB')
    return im
@lru_cache(maxsize=220)
def sprite(role,mood,pose,height,tick):
    return actor(role,mood,pose,tick,height)
def draw_actor(im,spec,t,duration,i):
    role,pose,mood,x,y,height=spec
    # Continuous 60Hz sampling, periodically repeating deterministic motion.
    tick=round(t*60)%(60 if pose=="walk" else 105)
    a=sprite(role,mood,pose,height,tick)
    if i==1:a=ImageOps.mirror(a)
    if height>=1250:
        a=a.crop((0,0,a.width,round(a.height*.58)))
        y=1280
    f=ease(t/.48)
    if pose=='walk':x+=int(155*ease(t/3.8))
    x+=int(18*(1-f))*(-1 if i==0 else 1)
    if role=='lan' and pose=='type':y-=45
    foot=a.getbbox()[3] if height<1250 and a.getbbox() else a.height
    yy=int(y-foot)
    im.alpha_composite(a,(int(x-a.width/2),yy))
@lru_cache(maxsize=24)
def phone_insert(heading,rows):
    card=Image.new('RGBA',(730,1110));d=ImageDraw.Draw(card)
    rr(d,(5,5,725,1105),66,'#243440','#14232D',5)
    rr(d,(30,30,700,1080),48,'#F4F7F8')
    rr(d,(276,47,455,62),8,'#394F5C')
    d.text((75,100),'ĐIỆN THOẠI',font=font(30,True),fill='#4F687B')
    line(d,[(75,150),(655,150)],'#D2DEE2',3)
    rr(d,(70,190,660,348),25,'#DCE7EA')
    f,lines=wrapped(d,heading,530,48)
    for i,l in enumerate(lines):d.text((365,220+i*56),l,font=f,fill=INK,anchor='mt')
    for i,row in enumerate(rows[:3]):
        y=380+i*170
        rr(d,(70,y,660,y+146),22,'#FFFFFF','#B7C8CF',2)
        f,lines=wrapped(d,row,500,40)
        for j,l in enumerate(lines):d.text((365,y+73-(len(lines)-1)*24+j*48),l,font=f,fill=INK,anchor='mm')
    d.text((365,985),'MINH HỌA',font=font(28,True),fill='#687D88',anchor='mm')
    rr(d,(270,1046,460,1056),5,'#637A84')
    return card

def panel(im,scene,t,cue,kind):
    age=t-cue
    if age<0:return
    f=ease(age/.35);title_text=scene['headline']
    if scene.get('rows'):
        # Dedicated close-up card: large text and separate surface, not a floating icon.
        card=cached_panel(scene['prop'],title_text,tuple(scene['rows']),900,620)
    else:card=cached_prop(scene['prop'],title_text,840,510,'card')
    if kind=='insert' and scene.get('presentation')=='phone':
        card=phone_insert(title_text,tuple(scene.get('rows',[])))
        x,y=175,235
    elif kind=='warning':
        card=cached_panel(scene['prop'],title_text,tuple(scene['rows']),900,470)
        x,y=65,950
    elif kind=='insert':
        x,y=(W-card.width)//2,540
    else:
        # Compact supported horizontal callout, separate from the action.
        card=Image.new('RGBA',(920,205));d=ImageDraw.Draw(card)
        rr(d,(0,0,919,204),25,'#FFF9EF','#B9C4C7',3)
        icon=cached_prop(scene['prop'],'',290,250,'object')
        icon=icon.crop((0,0,290,190));icon.thumbnail((180,160))
        card.alpha_composite(icon,(28,22))
        fnt=font(43,True);fnt,lines=wrapped(d,title_text,670,43)
        for j,ln in enumerate(lines):
            d.text((228,102-(len(lines)-1)*27+j*54),ln,font=fnt,fill=INK,anchor='lm')
        x,y=65,164
    y+=int((1-f)*60)
    # backing shadow: contrast is independent of environment palette
    d=ImageDraw.Draw(im)
    rr(d,(x+9,y+14,x+card.width+9,y+card.height+14),30,'#4C5C65')
    im.alpha_composite(card,(x,y))
def compose_directed(scene,v,t,duration,cue,groups):
    im=scenery(scene['set']).copy().convert('RGBA')
    d=ImageDraw.Draw(im);kind=scene['shot']
    # Close-up is a distinct editorial cut, with actor retained before and after insert.
    insert=kind!='warning' and (kind in ('insert','reaction') or scene.get('rows')) and cue<=t<cue+3.8
    if insert:
        im=Image.blend(im,Image.new('RGBA',im.size,'#253C4A'),.58)
    else:
        for i,spec in enumerate(scene['actors']):
            spec=list(spec)
            if kind=='reaction':spec[4]=1280;spec[5]=1500
            # During a compact callout, keep heads below the top panel; no abrupt scale jumps.
            if not scene.get('rows') and kind not in ('warning','reaction','insert'):
                amount=1
                if amount:
                    spec[5]=round(spec[5]-max(0,390-(spec[4]-spec[5]))*amount)
                    # Bucket size very slightly to avoid a separate rig for every pixel.
                    spec[5]=round(spec[5]/12)*12
            response=scene.get('reaction',{})
            if response and i==response.get('actor',0) and t>=cue:
                spec[1]=response.get('pose',spec[1]);spec[2]=response.get('mood',spec[2]);spec[3]+=response.get('dx',0)
            draw_actor(im,spec,t,duration,i)
    # foreground desk / parcel staging provides depth and contact.
    d=ImageDraw.Draw(im)
    if kind=='pressure' and not insert:
        rr(d,(100,1190,790,1320),18,'#9C9A8B','#536B76',5);monitor(d,205,925,460,275)
        rr(d,(250,1220,670,1270),8,'#607B88')
    if not insert and (kind=='arrival' or (scene['set']=='doorway' and kind=='dialogue')):
        rr(d,(645,1050,930,1285),15,'#D1A570','#715A42',6)
        line(d,[(645,1125),(930,1125)],'#8F6D4B',5);rect(d,(755,1050,810,1285),'#EBD1A1')
        rect(d,(680,1145,820,1210),'#F4E9D5','#BCAA8E',3)
        for j in range(3):line(d,[(695,1160+j*13),(803,1160+j*13)],'#9F9583',3)
    if kind=='warning':
        d.text((540,185),'CẢNH TỈNH',font=font(44,True),fill='#F5D594',anchor='mm')
    elif scene['phase']=='hook':
        rr(d,(55,72,540,128),13,'#253A49')
        d.text((77,84),'TÌNH HUỐNG GIẢ ĐỊNH',font=font(30,True),fill='#FFF8EA')
    else:
        rr(d,(55,72,540,128),13,'#253A49')
        d.text((77,84),'TÌNH HUỐNG GIẢ ĐỊNH',font=font(30,True),fill='#FFF8EA')
    # Do not plaster callouts throughout every shot: show for a short cue window.
    if kind=='warning' or insert or (not scene.get('rows') and kind not in ('insert','reaction') and cue<=t<cue+3.6):
        panel(im,scene,t,cue,'warning' if kind=='warning' else 'insert' if insert else kind)
    # Compact subtitle appears only while a timed phrase is active.
    draw_compact(im,groups,t,font,center_x=490,bottom=1600,max_w=810,size=52,max_h=220,style=scene.get('subtitle_style','compact'))
    if t>duration-.5 and scene['phase']=='lesson':
        im=Image.blend(im,Image.new('RGBA',im.size,'#233E4B'),ease((t-duration+.5)/.5))
    return im.convert('RGB')
def render_scene(task):
    name,i,s,v,d,duration=task
    cue=cue_time(s['cue'],v);groups=captions(v,[s['cue']]);n=math.ceil(duration*FPS)
    out=d/'clip.mp4'
    command=[ffmpeg_exe(),'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',str(d/'voice.mp3'),'-af','apad','-c:v','libx264','-preset','veryfast','-crf','17','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-t',str(n/FPS),'-movflags','+faststart',str(out)]
    p=subprocess.Popen(command,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for j in range(n):p.stdin.write(compose_directed(s,v,j/FPS,duration,cue,groups).tobytes())
        p.stdin.close();err=p.stderr.read()
        if p.wait():raise RuntimeError(err.decode())
    except BaseException:
        p.kill();p.wait();raise
    compose_directed(s,v,min(cue+.75,duration-1),duration,cue,groups).save(d/'preview.jpg',quality=92)
    sprite.cache_clear()
    print('RENDERED',name,i+1,n,flush=True)
    return name,i,out
