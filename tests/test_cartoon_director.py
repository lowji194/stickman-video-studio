import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_director import output_plan,shot_at,panel_layout
from cartoon_v3 import compose,validate
from cartoon_beats import resolve
class DirectorQA(unittest.TestCase):
 def test_boundary(self):
    for fps in (30,60):
        self.assertEqual(output_plan([{}],[180],fps)['frame'],'9:16')
        self.assertEqual(output_plan([{}],[180+1/fps],fps)['frame'],'16:9')
        self.assertEqual(output_plan([{},{}],[90,90],fps)['frames'],180*fps)
        self.assertEqual(output_plan([{},{}],[90.001,89.999],fps)['frame'],'16:9')
 def test_semantic_shots(self):
    s={'actors':[{}],'beats':[{'at':1,'prop':'chat','rows':['hello'],'hold':8}]}
    self.assertEqual(shot_at(s,.5,True)[0],'wide')
    self.assertEqual(shot_at(s,2,True)[0],'detail')
    self.assertEqual(shot_at(s,5,True)[0],'split')
    self.assertEqual(shot_at({'actors':[{},{}]},2,True)[0],'duet')
    self.assertEqual(shot_at({'phase':'consequence','actors':[{}]},2,True)[0],'reaction')
    self.assertEqual(shot_at({'actors':[{}],'beats':[{'at':0,'presentation':'object'}]},2,True)[0],'wide')
 def test_portrait_panels(self):
    for count in (1,2,3,4):
        boxes=[panel_layout('split',i,count,1080,1200,True) for i in range(count)]
        for x,y,w,h in boxes:
            self.assertGreaterEqual(y,600);self.assertLessEqual(x+w,950);self.assertLessEqual(y+h,1200)
 def test_frames(self):
    b=validate(json.loads((ROOT/'examples/cartoon/cambodia-v34.json').read_text()))
    for s in b['scenes']:
        v={'words':[{'w':w,'t':i*.28} for i,w in enumerate(s['voice_text'].split())]}
        s=resolve(dict(s,layout_policy='adaptive'),v)
        for t in (0,4,8):self.assertEqual(compose(s,t,12,'9:16').size,(1080,1920))
if __name__=='__main__':unittest.main()
