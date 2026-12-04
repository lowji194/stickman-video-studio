import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_v3 import *
class MotionQA(unittest.TestCase):
 def test_real_60hz(self):
    s={'actors':[{'role':'lan','pose':'talk','mood':'neutral','height':.72}]}
    frames=[compose(s,1+i/60,4).tobytes() for i in range(8)]
    self.assertGreaterEqual(len(set(frames)),7)
 def test_pose_blend(self):
    old=arm_joints('idle',1,1)[1];new=arm_joints('point',1,1)[1]
    self.assertEqual(blend_pt(old,new,0),old)
    self.assertEqual(blend_pt(old,new,1),new)
    self.assertEqual(smoothstep(.5),.5)
    self.assertLess(smoothstep(.1),.1)
 def test_fps(self):
    with self.assertRaises(ValueError):validate({'fps':12,'scenes':[]})
if __name__=='__main__':unittest.main()
