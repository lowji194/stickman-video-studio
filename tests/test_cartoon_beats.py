import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_v3 import *
from cartoon_beats import cue_time,resolve,bounds
class BeatsQA(unittest.TestCase):
 def test_hard_safe_bands(self):
    for frame,(w,h) in FRAMES.items():
     _,top,_,bottom=bounds(w,h)
     for camera in ('static','push','pull','pan_left','pan_right'):
      s={'title':'Kiểm chứng trước khi xuống tiền','label':'BÀI HỌC','camera':camera,'actors':[{'x':.5,'height':.8,'y':.4,'pose':'talk'}]}
      a=compose(s,1,4,frame)
      s['actors']=[];b=compose(s,1,4,frame)
      self.assertEqual(a.crop((0,0,w,top)).tobytes(),b.crop((0,0,w,top)).tobytes())
      self.assertEqual(a.crop((0,bottom,w,h)).tobytes(),b.crop((0,bottom,w,h)).tobytes())
 def test_cues(self):
    v={'words':[{'w':'Kiểm','t':1},{'w':'tra','t':1.2},{'w':'pháp','t':1.4},{'w':'lý.','t':1.6}]}
    self.assertEqual(cue_time('kiểm tra pháp lý',v),1)
    with self.assertRaises(ValueError):cue_time('not present',v)
    s={'actors':[{'events':[{'cue':'pháp lý','pose':'point'}]}],'beats':[{'cue':'kiểm tra','prop':'check'}]}
    b=resolve(s,v);self.assertEqual(b['actors'][0]['events'][0]['at'],1.4);self.assertEqual(b['beats'][0]['at'],1)
 def test_reveal(self):
    s={'actors':[{'role':'minh'}],'beats':[{'at':1,'prop':'money','text':'Tiền'}]}
    before=compose(s,.5,5);after=compose(s,2,5)
    self.assertNotEqual(before.crop((1200,300,1800,700)).tobytes(),after.crop((1200,300,1800,700)).tobytes())
 def test_antialias(self):
    a=actor('minh','happy','idle',3,1200).getchannel('A')
    hist=a.histogram()
    self.assertGreater(sum(hist[1:255]),2000)
if __name__=='__main__':unittest.main()
