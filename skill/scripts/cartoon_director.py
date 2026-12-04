"""Story-led presentation decisions; no subject-specific rules or forced template.
Explicit shot/presentation choices remain available to a storyboard author.
"""
import math
SHOTS=('auto','wide','reaction','duet','split','detail')
PRESENTATIONS=('auto','card','inset','object')
def output_plan(scenes, durations, fps):
    if fps not in (30,60) or not scenes or len(scenes)!=len(durations):
        raise ValueError('Invalid production timeline')
    if any(not math.isfinite(d) or d<=0 for d in durations):
        raise ValueError('Invalid scene duration')
    frames=sum(math.ceil(d*fps) for d in durations)
    return {'frame':'9:16' if frames<=180*fps else '16:9',
            'frames':frames,'duration':frames/fps,'fps':fps}
def estimate_duration(scene):
    return max(2,len(scene['voice_text'].split())*.28)+scene.get('tail',.65)
def shot_at(scene,t,portrait):
    active={}
    for beat in scene.get('beats',[]):
        if t>=beat.get('at',0):active[beat.get('track','main')]=beat
    beats=[b for b in active.values() if t-b.get('at',0)<=b.get('hold',5)]
    shot=scene.get('shot','auto')
    if shot=='auto':
        if beats and all(b.get('presentation')=='object' for b in beats):shot='wide'
        elif beats and any((b.get('rows') or b.get('presentation')=='inset') and t-b.get('at',0)<3.0 for b in beats):shot='detail'
        elif beats:shot='split'
        elif len([a for a in scene.get('actors',[]) if a.get('enter',0)<=t])>1:shot='duet'
        elif scene.get('phase') in ('consequence','resolution'):shot='reaction'
        else:shot='wide'
    if not beats and shot in ('detail','split'):shot='wide'
    return shot,beats
def actor_layout(shot,index,count,portrait):
    if shot=='detail':return None
    if portrait:
        if shot=='split':return ((index+1)/(count+1)*.89,.43 if count==1 else .35,.47)
        if shot=='reaction' and count==1:return (.46,.91,.96)
        if count==1:return (.46,.64,.92)
        return ((index+.5)/count*.90,.51,.91)
    if shot=='split':return ((index+.5)/count*.54,.58 if count==1 else .46,.91)
    return None
def panel_layout(shot,index,count,w,h,portrait):
    # reserve a consistent clear zone; use a grid only when multiple tracks coexist.
    cols=min(count,2);rows=math.ceil(count/cols);col=index%cols;row=index//cols
    if portrait:
        left,top,area_w,area_h=.045,.08 if shot=='detail' else .52,.83,.82 if shot=='detail' else .40
    else:
        left,top,area_w,area_h=(.12,.06,.76,.88) if shot=='detail' else (.56,.07,.40,.86)
    bw=int(w*area_w/cols*.94);bh=min(int(h*area_h/rows*.94),int(bw*(1.23 if shot=='detail' else .85)))
    return int(w*(left+area_w*(col+.5)/cols)-bw/2),int(h*(top+area_h*(row+.5)/rows)-bh/2),bw,bh
