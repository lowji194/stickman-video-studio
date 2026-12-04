"""Join scenes with exact per-scene video frame duration and monotonic CFR timestamps."""
import json, subprocess
from pathlib import Path
from ffmpeg_util import ffmpeg_exe
def join_clips(clips,out,fps):
    if fps not in (30,60) or not clips:raise ValueError('Invalid clip list')
    cmd=[ffmpeg_exe(),'-y','-v','error']
    filters=[];labels=[]
    for i,p in enumerate(clips):
        p=Path(p)
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','json',str(p)]))
        n=int(probe['streams'][0]['nb_frames']);duration=n/fps
        cmd+=['-i',str(p)]
        filters += [f'[{i}:v]settb=1/{fps},setpts=N[v{i}]',f'[{i}:a]aresample=48000,asetpts=PTS-STARTPTS,apad,atrim=duration={duration:.9f}[a{i}]']
        labels.append(f'[v{i}][a{i}]')
    filters.append(''.join(labels)+f'concat=n={len(clips)}:v=1:a=1[vj][a]')
    filters.append(f'[vj]settb=1/{fps},setpts=N[v]')
    cmd+=['-filter_complex_threads','2','-filter_complex',';'.join(filters),'-map','[v]','-map','[a]','-r',str(fps),'-fps_mode','cfr','-c:v','libx264','-preset','veryfast','-crf','17','-threads','3','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-movflags','+faststart',str(out)]
    subprocess.run(cmd,check=True)
    return Path(out)
