import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from PIL import Image
from cartoon_v3 import actor,font,compose,captions,validate,PALETTE
from cartoon_subtitles import draw_compact,active_caption
from cartoon_costumes import COSTUMES,ROLE_LABELS
class V36(unittest.TestCase):
 def setUp(self):
    self.words={'text':'Xin chào.','words':[{'w':'Xin','t':.5,'d':.2},{'w':'chào','t':.75,'d':.25}]}
 def test_caption_disappears(self):
    g=captions(self.words,['chào'])
    for mode in ('RGB','RGBA'):
        im=Image.new(mode,(1080,1920),'#AABBCC');original=im.tobytes()
        for t in (0,2.5):
            self.assertIsNone(draw_compact(im,g,t,font,490,1600,810,52,220));self.assertEqual(im.tobytes(),original)
        box=draw_compact(im,g,.8,font,490,1600,810,52,220)
        self.assertIsNotNone(box);self.assertLess(box[2]-box[0],400);self.assertLess(box[3]-box[1],100)
 def test_caption_stable_width(self):
    g=captions(self.words)
    im=Image.new('RGB',(1080,1920))
    a=draw_compact(im,g,.55,font,490,1600,810,52,220)
    b=draw_compact(im,g,.9,font,490,1600,810,52,220)
    self.assertEqual(a,b)
 def test_silence_and_final_tail(self):
    v={'text':'Một câu. Hai câu.','words':[{'w':'Một','t':0,'d':.2},{'w':'câu','t':.2,'d':.2},{'w':'Hai','t':3,'d':.2},{'w':'câu','t':3.3,'d':.2}]}
    g=captions(v)
    # Test the real timed final group, regardless of segmentation of short phrase.
    self.assertIsNone(active_caption(g,4))
 def test_outline_bounds(self):
    g=captions(self.words)
    box=draw_compact(Image.new('RGBA',(1080,1920)),g,.8,font,490,1600,810,52,220,'outline')
    self.assertLess(box[2],990);self.assertEqual(box[3],1600)
 def test_costume_distinction(self):
    for role in COSTUMES:
        self.assertIn(role,PALETTE);self.assertIn(role,ROLE_LABELS);self.assertTrue(actor(role,'neutral','idle',0,600).getbbox())
    self.assertNotEqual(actor('officer','neutral','idle',0,600).tobytes(),actor('police_vn','neutral','idle',0,600).tobytes())
    self.assertNotEqual(actor('worker','neutral','idle',0,600).tobytes(),actor('shipper','neutral','idle',0,600).tobytes())
 def test_validate_new_presets(self):
    validate({'scenes':[{'voice_text':'Kiểm tra.','actors':[{'role':'police_vn'}],'subtitle_style':'outline'}]})
    with self.assertRaises(ValueError):validate({'scenes':[{'voice_text':'Kiểm tra.','actors':[{}],'subtitle_style':'unknown'}]})
if __name__=='__main__':unittest.main()
