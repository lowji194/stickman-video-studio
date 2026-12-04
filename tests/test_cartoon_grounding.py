import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from PIL import Image
from directed_short import draw_actor,compose_directed,captions,cue_time
from tts import get_provider
class GroundingQA(unittest.TestCase):
 def test_shoes_are_on_baseline(self):
    for role in ('lan','minh','police_vn','shipper','bank_staff'):
      for t in (0,.35,1.05):
        im=Image.new('RGBA',(1080,1920))
        draw_actor(im,[role,'idle','neutral',540,1370,900],t,4,0)
        box=im.getbbox()
        self.assertIsNotNone(box)
        self.assertEqual(box[3],1370)
 def test_new_story(self):
    b=json.loads((ROOT/'examples/directed/bank-story.json').read_text())
    self.assertEqual(len(b['scenes']),6)
    for s in b['scenes']:
        v={'text':s['voice_text'],'words':[{'w':w,'t':i*.28,'d':.28} for i,w in enumerate(s['voice_text'].split())]}
        cue=cue_time(s['cue'],v)
        self.assertEqual(compose_directed(s,v,cue+.5,15,cue,captions(v)).size,(1080,1920))
 def test_saydi_provider(self):
    self.assertEqual(get_provider('saydi').META['timestamps'],'estimated')
if __name__=='__main__':unittest.main()
