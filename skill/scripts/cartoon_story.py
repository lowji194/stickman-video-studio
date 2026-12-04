"""Production checks and narration timing for reusable storyboards."""
import json, math, subprocess
from cartoon_beats import norm
STAGES=('hook','setup','escalation','consequence','resolution','lesson')
def validate_story(board):
    if not board.get('complete_story'):return
    scenes=board['scenes']
    phases=[s.get('phase') for s in scenes]
    if len(phases)<6 or any(p not in STAGES for p in phases) or phases[0]!='hook' or phases[-1]!='lesson':
        raise ValueError('Câu chuyện cần mở đầu, diễn biến, hậu quả, giải quyết và bài học.')
    if set(phases)!=set(STAGES) or sorted(phases,key=STAGES.index)!=phases:
        raise ValueError('Thiếu hoặc sai thứ tự giai đoạn kể chuyện')
    if len(' '.join(s['voice_text'] for s in scenes).split())<120:
        raise ValueError('Kịch bản hoàn chỉnh cần tối thiểu 120 âm tiết')
def audio_duration(audio):
    p=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(audio)]))
    n=float(p['format']['duration'])
    if not math.isfinite(n) or n<=0:raise ValueError('Invalid audio duration')
    return n
def scene_duration(scene,voice,audio):
    actual=audio_duration(audio)
    last=max((float(w['t'])+float(w.get('d',0)) for w in voice.get('words',[])),default=0)
    if last>actual+.25:raise ValueError('Word timing exceeds audio duration')
    # Reject clearly truncated TTS, while allowing tokenization differences.
    expected=norm(scene['voice_text'])
    spoken=[x for w in voice.get('words',[]) for x in norm(w['w'])]
    if expected and spoken and expected[-1] != spoken[-1]:
        raise ValueError('TTS thiếu từ kết thúc: '+expected[-1])
    tail=float(scene.get('tail',.65))
    return max(actual,last,float(voice.get('duration',0)))+tail
