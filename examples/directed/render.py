import json,sys,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor,as_completed
import tts
from directed_short import *
ROOT=Path(sys.argv[1] if len(sys.argv)>1 else '/tmp/stickman-directed')
stories=json.load(open('examples/directed/stories.json'))
def prep(job):
    name,i,s=job;d=ROOT/name/f'scene-{i:02d}';d.mkdir(parents=True,exist_ok=True)
    v=tts.synthesize('edge',{},s['voice_text'],str(d),'vi-VN-NamMinhNeural',1.0)
    s=dict(s,tail=2.5 if s['phase']=='lesson' else .55)
    duration=scene_duration(s,v,d/'voice.mp3');cue_time(s['cue'],v)
    print('TTS',name,i+1,round(duration,2),flush=True)
    return name,i,s,v,d,duration
if __name__=='__main__':
    jobs=[(name,i,s) for name,b in stories.items() for i,s in enumerate(b['scenes'])]
    with ThreadPoolExecutor(max_workers=3) as tp:
        prepared=list(tp.map(prep,jobs))
    for name,b in stories.items():
        plan=output_plan(b['scenes'],[x[-1] for x in prepared if x[0]==name],60)
        assert plan['frame']=='9:16';(ROOT/name/'production-plan.json').write_text(json.dumps(plan))
        print('PLAN',name,plan,flush=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        results=[f.result() for f in as_completed([pool.submit(render_scene,t) for t in prepared])]
    for name in stories:
        clips=[p for n,i,p in sorted(results,key=lambda x:x[1]) if n==name]
        out=join_clips(clips,ROOT/name/'video.mp4',60)
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
        print('COMPLETE',name,subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,nb_frames,avg_frame_rate,duration','-of','compact',str(out)]).decode(),flush=True)
