"""Narration cues and clean illustrated story objects."""
import re, unicodedata, copy
from functools import lru_cache
from PIL import Image, ImageDraw
PROPS=('office','money','brand','contract','ownership','cashflow','calendar','investigation','warning','check','shield')
def norm(s):
    return re.sub(r'[^\w ]','',unicodedata.normalize('NFC',str(s)).casefold()).split()
def cue_time(cue,voice):
    want=norm(cue)
    tokens=[(x,float(w['t'])) for w in voice.get('words',[]) for x in norm(w['w'])]
    for i in range(len(tokens)-len(want)+1):
        if want and [v[0] for v in tokens[i:i+len(want)]]==want:return tokens[i][1]
    raise ValueError('Narration cue not found: '+cue)
def resolve(scene,voice):
    s=copy.deepcopy(scene)
    for obj in s.get('actors',[]):
        if obj.get('cue'):obj['enter']=cue_time(obj['cue'],voice)
        for e in obj.get('events',[]):
            if e.get('cue'):e['at']=cue_time(e['cue'],voice)
        obj['events']=sorted(obj.get('events',[]),key=lambda e:e.get('at',0))
    for b in s.get('beats',[]):
        if b.get('cue'):b['at']=cue_time(b['cue'],voice)
    s['beats']=sorted(s.get('beats',[]),key=lambda b:b.get('at',0))
    return s
def ease(f):return 1-(1-max(0,min(1,f)))**3
def bounds(w,h):return (0,round(h*.18),w,round(h*.83))
def prop_card(kind,text,w,h,font):
    # Render 2x, then downsample once, including outlines.
    W,H=w*2,h*2
    im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im)
    ink='#252D3A';green='#45836A';blue='#6084AD'
    d.rounded_rectangle((5,5,W-6,H-6),radius=W//18,fill='#FFFDFA',outline='#C9D3DA',width=4)
    cx=W//2;cy=int(H*.39);r=int(min(W,H)*.26);lw=max(4,r//12)
    def line(p,c=ink):d.line(p,fill=c,width=lw,joint='curve')
    def box(b,c):d.rounded_rectangle(b,radius=12,fill=c,outline=ink,width=lw)
    if kind=='money':
        for shift in (-r//5,0):
            box((cx-r+shift,cy-r//2+shift,cx+r+shift,cy+r//2+shift),'#CDE7CB')
        d.ellipse((cx-r//3,cy-r//3,cx+r//3,cy+r//3),outline=green,width=lw)
        line([(cx-r//5,cy),(cx+r//5,cy)],green)
    elif kind in ('contract','ownership','investigation'):
        box((cx-r*.7,cy-r,cx+r*.7,cy+r),'#F5E6C8')
        for j in range(4):line([(cx-r*.44,cy-r*.55+j*r*.33),(cx+r*.42,cy-r*.55+j*r*.33)],blue)
        if kind=='investigation':
            d.ellipse((cx+r*.1,cy+r*.05,cx+r*.9,cy+r*.85),fill='#D1E5EF',outline=ink,width=lw)
            line([(cx+r*.75,cy+r*.72),(cx+r*1.13,cy+r*1.04)])
    elif kind in ('brand','office'):
        box((cx-r,cy-r*.65,cx+r,cy+r*.85),'#D0DFEA')
        for i in (-.55,0,.55):
            for j in (-.30,.27):
                d.rectangle((cx+i*r-r*.14,cy+j*r-r*.14,cx+i*r+r*.14,cy+j*r+r*.14),fill='#FFFDF8')
        line([(cx-r,cy-r*.65),(cx,cy-r),(cx+r,cy-r*.65)])
    elif kind=='cashflow':
        line([(cx-r,cy-r),(cx-r,cy+r*.8),(cx+r,cy+r*.8)],blue)
        line([(cx-r*.8,cy+r*.45),(cx-r*.25,cy-r*.1),(cx+r*.15,cy+r*.15),(cx+r*.82,cy-r*.65)],green)
    elif kind=='calendar':
        box((cx-r,cy-r*.8,cx+r,cy+r*.85),'#E2EDF5')
        line([(cx-r,cy-r*.3),(cx+r,cy-r*.3)])
        for i in (-.5,0,.5):
            for j in (.1,.55):d.ellipse((cx+i*r-5,cy+j*r-5,cx+i*r+5,cy+j*r+5),fill=ink)
    elif kind=='warning':
        d.polygon([(cx,cy-r),(cx+r,cy+r*.8),(cx-r,cy+r*.8)],fill='#F5C76E',outline=ink,width=lw)
        line([(cx,cy-r*.35),(cx,cy+r*.22)])
        d.ellipse((cx-lw//2,cy+r*.45,cx+lw//2,cy+r*.45+lw),fill=ink)
    else:
        d.ellipse((cx-r,cy-r,cx+r,cy+r),fill='#D9EDDF',outline=green,width=lw)
        line([(cx-r*.55,cy),(cx-r*.1,cy+r*.45),(cx+r*.6,cy-r*.45)],green)
    f=font(max(24,int(W*.105)),True)
    while d.textlength(text,font=f)>W*.87 and f.size>24:f=font(f.size-2,True)
    d.text((cx,H*.81),text,font=f,fill=ink,anchor='mm')
    return im.resize((w,h),Image.Resampling.LANCZOS)
