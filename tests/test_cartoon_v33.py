import sys,unittest,tempfile,subprocess,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'skill/scripts'),str(ROOT/'app/backend')]
from cartoon_v3 import *
from cartoon_beats import resolve
from cartoon_mux import join_clips
class V33(unittest.TestCase):
 def test_catalog(self):
    self.assertGreaterEqual(len(PALETTE),18)
    self.assertEqual(len(POSES),15)
    self.assertEqual(len(BACKGROUNDS),15)
    self.assertEqual(len(PROPS),27)
    for name in PROPS:
     self.assertTrue(cached_prop(name,name,240,210,'object').getbbox())
    for name in BACKGROUNDS:
     self.assertEqual(background(name,640,360).size,(640,360))
 def test_examples(self):
    for name in ('shark-thuy','cambodia-scam','cambodia-v33','online-shopping-v33'):
     b=validate(json.loads((ROOT/'examples/cartoon'/f'{name}.json').read_text()))
     for s in b['scenes']:
      v={'words':[{'w':w,'t':i*.28} for i,w in enumerate(s['voice_text'].split())]}
      r=resolve(s,v);self.assertEqual(compose(r,2,5,b['frame']).size,FRAMES[b['frame']])
 def test_background_switch(self):
    s={'background':'bedroom','background_events':[{'at':1,'background':'workroom'}],'actors':[{'role':'lan'}]}
    a=compose(s,.8,3);b=compose(s,1.8,3)
    self.assertNotEqual(a.crop((1100,210,1750,550)).tobytes(),b.crop((1100,210,1750,550)).tobytes())
 def test_tracks(self):
    s={'actors':[{'role':'lan','x':.2}],'beats':[{'at':0,'prop':'passport','x':.53,'width':.2,'track':'a','mode':'object'},{'at':1,'prop':'lock','x':.82,'width':.2,'track':'b','mode':'object'}]}
    a=compose(s,2,4);s['beats']=s['beats'][1:];b=compose(s,2,4)
    self.assertNotEqual(a.crop((850,300,1200,700)).tobytes(),b.crop((850,300,1200,700)).tobytes())
 def test_join(self):
    with tempfile.TemporaryDirectory() as d:
     d=Path(d);clips=[]
     for i,n in enumerate((19,23,31)):
      p=d/f'{i}.mp4';subprocess.run([ffmpeg_exe(),'-y','-v','error','-f','lavfi','-i','color=c=blue:s=320x240:r=60','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t',str(n/60),'-c:v','libx264','-c:a','aac','-pix_fmt','yuv420p',str(p)],check=True);clips.append(p)
     out=join_clips(clips,d/'out.mp4',60)
     probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames,avg_frame_rate','-of','json',str(out)]))
     self.assertEqual(int(probe['streams'][0]['nb_frames']),73)
     self.assertEqual(probe['streams'][0]['avg_frame_rate'],'60/1')
     subprocess.run([ffmpeg_exe(),'-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
if __name__=='__main__':unittest.main()
