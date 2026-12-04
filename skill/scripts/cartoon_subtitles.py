"""Compact, time-bounded captions shared by both cartoon renderers."""
from PIL import Image,ImageDraw
from overlay import build_captions
def timed_captions(voice,keywords=()):
    groups=build_captions(voice,keywords=keywords)
    words=voice.get('words',[]);i=0
    for j,g in enumerate(groups):
        n=len(g['words']);last=words[i+n-1]
        end=float(last['t'])+max(.08,float(last.get('d',.24)))
        following=groups[j+1]['start'] if j+1<len(groups) else float('inf')
        g['end']=min(following,end+.14)
        i+=n
    return groups

def active_caption(groups,t):
    return next((g for g in reversed(groups) if g['start']<=t<g.get('end',g['words'][-1]['t']+.30)),None)

def caption_layout(group,font_fn,size,max_w,max_h):
    # Stable complete phrase, natural wrapping, at most two lines.
    while size>=16:
        f=font_fn(size,True);space=f.getlength(' ');lines=[];row=[];width=0
        for word in group['words']:
            wd=f.getlength(word['text'])
            if row and width+space+wd>max_w:
                lines.append((row,width));row=[];width=0
            width+=(space if row else 0)+wd;row.append(word)
        if row:lines.append((row,width))
        line_h=round(size*1.25);px=round(size*.40);py=round(size*.20)
        bw=round(max(x[1] for x in lines))+2*px
        bh=line_h*len(lines)+2*py
        if len(lines)<=2 and bw<=max_w+2*px and bh<=max_h:return f,lines,bw,bh,line_h,px,py
        size-=2
    return None

def draw_compact(im,groups,t,font_fn,center_x,bottom,max_w,size,max_h,style='compact'):
    g=active_caption(groups,t)
    if not g:return None
    layout=caption_layout(g,font_fn,size,max_w,max_h)
    if not layout:return None
    f,lines,bw,bh,line_h,px,py=layout
    x=max(0,min(im.width-bw,round(center_x-bw/2)));y=round(bottom-bh)
    if y<0:return None
    patch=Image.new('RGBA',(bw,bh));d=ImageDraw.Draw(patch)
    if style!='outline':d.rounded_rectangle((0,0,bw-1,bh-1),radius=max(8,py),fill=(19,28,39,200))
    for i,(row,width) in enumerate(lines):
        xx=(bw-width)/2; yy=py+i*line_h+line_h/2
        for word in row:
            # Whole phrase stays still while spoken words are emphasized.
            spoken=word['t']<=t
            fill='#FFD681' if spoken and word.get('key') else '#FFFFFF' if spoken else '#CFD4DA'
            if style=='outline':
                d.text((xx,yy),word['text'],font=f,fill=fill,anchor='lm',stroke_width=max(2,f.size//18),stroke_fill='#17212B')
            else:d.text((xx,yy),word['text'],font=f,fill=fill,anchor='lm')
            xx+=f.getlength(word['text']+' ')
    if im.mode=='RGBA':im.alpha_composite(patch,(x,y))
    else:im.paste(patch,(x,y),patch)
    return (x,y,x+bw,y+bh)
