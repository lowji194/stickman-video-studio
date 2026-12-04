import copy,json,subprocess,tempfile,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_v3 import validate,compose,FRAMES
from cartoon_story import scene_duration
from cartoon_beats import resolve
from ffmpeg_util import ffmpeg_exe
class CompleteStory(unittest.TestCase):
 def board(self,name='cambodia-v34'):
    return json.loads((ROOT/'examples/cartoon'/f'{name}.json').read_text())
 def test_story_structure(self):
    for name in ('cambodia-v34','online-shopping-v34'):
        b=self.board(name);validate(b)
        self.assertEqual(b['scenes'][-1]['tail'],2.5)
        b['scenes'].pop();self.assertRaises(ValueError,validate,b)
 def test_actual_audio_duration(self):
    with tempfile.TemporaryDirectory() as d:
        a=Path(d)/'voice.wav'
        subprocess.run([ffmpeg_exe(),'-v','error','-y','-f','lavfi','-i','sine=frequency=440:sample_rate=24000','-t','2.5',str(a)],check=True)
        s={'voice_text':'Xin chào.','tail':2.5}
        v={'duration':1.,'words':[{'w':'Xin','t':0,'d':.3},{'w':'chào','t':.4,'d':.5}]}
        self.assertAlmostEqual(scene_duration(s,v,a),5.,places=2)
        v['words'].pop();self.assertRaises(ValueError,scene_duration,s,v,a)
 def test_interfaces_and_cues(self):
    for name in ('cambodia-v34','online-shopping-v34'):
        b=self.board(name)
        for s in b['scenes']:
            v={'words':[{'w':w,'t':i*.28} for i,w in enumerate(s['voice_text'].split())]}
            r=resolve(s,v)
            self.assertEqual(compose(r,4,10).size,FRAMES['16:9'])
 def test_safe_bands_with_detail(self):
    b=self.board()
    s=b['scenes'][0];v={'words':[{'w':w,'t':i*.28} for i,w in enumerate(s['voice_text'].split())]}
    r=resolve(s,v)
    for frame,(w,h) in FRAMES.items():
        a=compose(r,5,10,frame)
        other=copy.deepcopy(r);other['actors']=[];other['beats']=[]
        c=compose(other,5,10,frame)
        self.assertEqual(a.crop((0,0,w,round(h*.18))).tobytes(),c.crop((0,0,w,round(h*.18))).tobytes())
if __name__=='__main__':unittest.main()
