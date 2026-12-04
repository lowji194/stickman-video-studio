"""Narration cues and clean illustrated story objects."""
import re, unicodedata, copy
from functools import lru_cache
from PIL import Image, ImageDraw
PROPS=('office','money','brand','contract','ownership','cashflow','calendar','investigation','warning','check','shield','chat','passport','suitcase','bus','computer','phone','location','lock','family','id_card','bank_card','receipt','parcel','medical','shopping','house')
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
    for b in s.get('background_events',[]):
        if b.get('cue'):b['at']=cue_time(b['cue'],voice)
    s['background_events']=sorted(s.get('background_events',[]),key=lambda b:b.get('at',0))
    for b in s.get('beats',[]):
        if b.get('cue'):b['at']=cue_time(b['cue'],voice)
    s['beats']=sorted(s.get('beats',[]),key=lambda b:b.get('at',0))
    return s
def ease(f):return 1-(1-max(0,min(1,f)))**3
def bounds(w,h):return (0,round(h*.18),w,round(h*.83))
def prop_card(kind,text,w,h,font,mode='card'):
    # Render 2x, then downsample once, including outlines.
    W,H=w*2,h*2
    im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im)
    ink='#252D3A';green='#45836A';blue='#6084AD'
    if mode=='card':d.rounded_rectangle((5,5,W-6,H-6),radius=W//18,fill='#FFFDFA',outline='#C9D3DA',width=4)
    cx=W//2;cy=int(H*.39);r=int(min(W,H)*.26);lw=max(4,r//12)
    def line(p,c=ink):d.line(p,fill=c,width=lw,joint='curve')
    def box(b,c):d.rounded_rectangle(b,radius=12,fill=c,outline=ink,width=lw)
    if kind in ('chat','phone'):
        box((cx-r*.64,cy-r*1.12,cx+r*.64,cy+r*1.12),'#D7E5ED')
        box((cx-r*.49,cy-r*.91,cx+r*.49,cy+r*.79),'#F9FBFD')
        for i in range(3):
            x=cx-r*.38+(i%2)*r*.24;y=cy-r*.64+i*r*.43
            box((x,y,x+r*.52,y+r*.24),'#B3D5C6' if i%2 else '#C6D9ED')
        d.ellipse((cx-lw,cy+r*.87,cx+lw,cy+r*.99),fill=ink)
    elif kind=='passport':
        box((cx-r*.75,cy-r,cx+r*.75,cy+r),'#527C68')
        d.ellipse((cx-r*.35,cy-r*.46,cx+r*.35,cy+r*.24),outline='#F0D99C',width=lw)
        d.ellipse((cx-r*.15,cy-r*.46,cx+r*.15,cy+r*.24),outline='#F0D99C',width=lw)
        line([(cx-r*.32,cy-r*.10),(cx+r*.32,cy-r*.10)],'#F0D99C')
        line([(cx-r*.32,cy+r*.58),(cx+r*.32,cy+r*.58)],'#F0D99C')
    elif kind=='suitcase':
        box((cx-r*.30,cy-r,cx+r*.30,cy-r*.55),'#B3C8D8')
        box((cx-r*.85,cy-r*.62,cx+r*.85,cy+r*.89),'#D5A87A')
        for x in (-.45,.45):line([(cx+x*r,cy-r*.55),(cx+x*r,cy+r*.81)])
        for x in (-.58,.58):d.ellipse((cx+x*r-lw,cy+r*.83,cx+x*r+lw,cy+r*1.05),fill=ink)
    elif kind=='bus':
        box((cx-r*1.12,cy-r*.64,cx+r*1.12,cy+r*.63),'#8AAFC3')
        for x in (-.92,-.29,.34):box((cx+x*r,cy-r*.47,cx+(x+.50)*r,cy+r*.02),'#E1F0F4')
        for x in (-.70,.70):d.ellipse((cx+x*r-r*.22,cy+r*.38,cx+x*r+r*.22,cy+r*.82),fill=ink)
    elif kind=='computer':
        box((cx-r,cy-r*.80,cx+r,cy+r*.40),'#53677A')
        box((cx-r*.85,cy-r*.64,cx+r*.85,cy+r*.24),'#DAE9F1')
        line([(cx,cy+r*.42),(cx,cy+r*.72)]);line([(cx-r*.53,cy+r*.75),(cx+r*.53,cy+r*.75)])
    elif kind=='location':
        d.ellipse((cx-r*.65,cy-r*.94,cx+r*.65,cy+r*.36),fill='#D78B7E',outline=ink,width=lw)
        d.polygon([(cx-r*.48,cy+r*.04),(cx+r*.48,cy+r*.04),(cx,cy+r*.98)],fill='#D78B7E')
        d.ellipse((cx-r*.23,cy-r*.52,cx+r*.23,cy-r*.06),fill='#FFF9F3',outline=ink,width=lw)
    elif kind=='lock':
        d.arc((cx-r*.48,cy-r*.95,cx+r*.48,cy+r*.02),180,360,fill=ink,width=lw*2)
        box((cx-r*.71,cy-r*.28,cx+r*.71,cy+r*.75),'#E2B96F')
        d.ellipse((cx-lw,cy+r*.02,cx+lw,cy+r*.02+2*lw),fill=ink)
        line([(cx,cy+r*.12),(cx,cy+r*.44)])
    elif kind=='family':
        for x,dy,c in ((-.53,.04,'#E5A1A5'),(.53,.04,'#91B5D2'),(0,.40,'#E5BF7E')):
            d.ellipse((cx+x*r-r*.26,cy+dy*r-r*.76,cx+x*r+r*.26,cy+dy*r-r*.24),fill='#F5D4B8',outline=ink,width=lw)
            box((cx+x*r-r*.35,cy+dy*r-r*.19,cx+x*r+r*.35,cy+dy*r+r*.43),c)
    elif kind in ('id_card','bank_card'):
        box((cx-r,cy-r*.60,cx+r,cy+r*.60),'#C6D8E8' if kind=='id_card' else '#C4D7BE')
        if kind=='id_card':
            d.ellipse((cx-r*.78,cy-r*.30,cx-r*.31,cy+r*.17),fill='#F1D2B9',outline=ink,width=lw)
            for j in range(3):line([(cx-r*.08,cy-r*.28+j*r*.26),(cx+r*.76,cy-r*.28+j*r*.26)],blue)
        else:
            line([(cx-r*.89,cy-r*.17),(cx+r*.89,cy-r*.17)],ink)
            box((cx-r*.71,cy+r*.08,cx-r*.25,cy+r*.39),'#E6D294')
    elif kind=='parcel':
        box((cx-r*.83,cy-r*.71,cx+r*.83,cy+r*.83),'#DEBC91')
        line([(cx-r*.83,cy-r*.34),(cx+r*.83,cy-r*.34)]);line([(cx,cy-r*.71),(cx,cy+r*.83)])
    elif kind=='medical':
        box((cx-r*.80,cy-r*.59,cx+r*.80,cy+r*.70),'#F7F9F8')
        line([(cx,cy-r*.38),(cx,cy+r*.49)],'#D07575',);line([(cx-r*.44,cy+r*.06),(cx+r*.44,cy+r*.06)],'#D07575')
    elif kind=='shopping':
        box((cx-r*.77,cy-r*.42,cx+r*.77,cy+r*.83),'#E3B687')
        d.arc((cx-r*.46,cy-r*.95,cx+r*.46,cy+r*.13),180,360,fill=ink,width=lw)
    elif kind=='house':
        box((cx-r*.74,cy-r*.18,cx+r*.74,cy+r*.81),'#D2E1EC')
        d.polygon([(cx-r,cy-r*.18),(cx,cy-r*.94),(cx+r,cy-r*.18)],fill='#D6A58B',outline=ink,width=lw)
        box((cx-r*.20,cy+r*.16,cx+r*.20,cy+r*.81),'#A3BAC9')
    elif kind=='shield':
        d.polygon([(cx-r*.75,cy-r*.68),(cx,cy-r*.96),(cx+r*.75,cy-r*.68),(cx+r*.66,cy+r*.21),(cx,cy+r*.88),(cx-r*.66,cy+r*.21)],fill='#CDE4D8',outline=green,width=lw)
        line([(cx-r*.38,cy),(cx-r*.09,cy+r*.29),(cx+r*.42,cy-r*.28)],green)
    elif kind=='money':
        for shift in (-r//5,0):
            box((cx-r+shift,cy-r//2+shift,cx+r+shift,cy+r//2+shift),'#CDE7CB')
        d.ellipse((cx-r//3,cy-r//3,cx+r//3,cy+r//3),outline=green,width=lw)
        line([(cx-r//5,cy),(cx+r//5,cy)],green)
    elif kind in ('contract','ownership','investigation','receipt'):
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
    if text:
        if mode=='object':d.rounded_rectangle((int(W*.05),int(H*.72),int(W*.95),int(H*.91)),radius=12,fill='#FFFDF8')
        d.text((cx,H*.81),text,font=f,fill=ink,anchor='mm')
    return im.resize((w,h),Image.Resampling.LANCZOS)
