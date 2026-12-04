import sys,unittest,tempfile,io,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_v3 import *
from kinds.cartoon import provider
class Cartoon(unittest.TestCase):
 def test_rig(self):
    for role in PALETTE:
     for mood in MOODS:
      for pose in POSES:self.assertIsNotNone(actor(role,mood,pose,3).getbbox())
    self.assertNotEqual(actor('minh','happy','talk',4).tobytes(),actor('minh','happy','talk',8).tobytes())
 def test_frame(self):
    s={'voice_text':'Minh thử.','actors':[{'pose':'talk'}]}
    validate({'scenes':[s]})
    for frame,size in FRAMES.items():self.assertEqual(compose(s,1,2,frame).size,size)
 def test_asset(self):
    with tempfile.TemporaryDirectory() as d:
     im=Image.new('RGB',(100,100),'#00FF00');ImageDraw.Draw(im).rectangle((20,20,80,90),fill='#FFC9A0');buf=io.BytesIO();im.save(buf,format='PNG')
     name=provider.store_image(buf.getvalue(),d)
     self.assertTrue(safe_asset(d,name).exists())
     with self.assertRaises(ValueError):safe_asset(d,'../abc')
 def test_validation(self):
    with self.assertRaises(ValueError):validate({'scenes':[{'voice_text':'a','actors':[{'pose':'invalid'}]}]})
if __name__=='__main__':unittest.main()
