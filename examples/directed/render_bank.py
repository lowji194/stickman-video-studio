import json,os,sys,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor,as_completed
import tts
from tts import saydi
from directed_short import render_scene,scene_duration,cue_time,output_plan,join_clips
ROOT=Path(sys.argv[1] if len(sys.argv)>1 else '/tmp/stickman-bank')
STORY=json.load(open('examples/directed/bank-story.json'))
PROVIDER=os.environ.get('STICKMAN_NARRATOR','saydi')
VOICE=saydi.DEFAULT_VOICE if PROVIDER=='saydi' else 'vi-VN-NamMinhNeural'
def prepare(pair):
    i,s=pair;d=ROOT/f'scene-{i:02d}';d.mkdir(parents=True,exist_ok=True)
    s=dict(s,tail=2.5 if s['phase']=='lesson' else .55)
    cached=d/'voice.json'
    v=json.loads(cached.read_text()) if cached.is_file() and (d/'voice.mp3').is_file() else {}
    if v.get('text')!=s['voice_text'] or not v.get('voice','').startswith(PROVIDER+':'+VOICE+':'):
        v=tts.synthesize(PROVIDER,{},s['voice_text'],str(d),VOICE,.95 if PROVIDER=='saydi' else 1.0)
    duration=scene_duration(s,v,d/'voice.mp3');cue_time(s['cue'],v)
    print('TTS',i+1,round(duration,2),flush=True)
    return 'bank',i,s,v,d,duration
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as pool:jobs=list(pool.map(prepare,enumerate(STORY['scenes'])))
    plan=output_plan(STORY['scenes'],[j[-1] for j in jobs],60);assert plan['frame']=='9:16'
    (ROOT/'production-plan.json').write_text(json.dumps(plan))
    print('PLAN',plan,flush=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        results=[f.result() for f in as_completed([pool.submit(render_scene,j) for j in jobs])]
    out=join_clips([p for _,i,p in sorted(results,key=lambda x:x[1])],ROOT/'video.mp4',60)
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
    print('COMPLETE',subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,avg_frame_rate,nb_frames,duration','-of','compact',str(out)]).decode(),flush=True)
