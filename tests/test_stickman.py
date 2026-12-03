"""Deterministic CPU smoke tests. No network, AI keys or TTS service needed."""
import hashlib
import json
import random
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skill/scripts'))
from stickman_style import MOODS,POSES,MOTIONS,SCENES,motion_spec
from sketch import build_element,THEMES
from animate import build_shot,compose_frame
from timeline import build_timeline
import safe_area

BASE={"type":"stick","style":"story","x":540,"y":400,"h":600,"hair":"side_part"}
def geometry(el):
    return hashlib.sha256(repr([(s.pts,s.color,s.fill) for s in el.strokes]).encode()).hexdigest()

class StickmanTest(unittest.TestCase):
    def test_all_characters(self):
        moods=set(); poses=set()
        for mood in MOODS:
            for pose in POSES:
                element=build_element(dict(BASE,mood=mood,pose=pose),THEMES["vi"],random.Random(1))
                self.assertTrue(element.strokes)
                if pose=="stand": moods.add(geometry(element))
                if mood=="happy": poses.add(geometry(element))
        self.assertEqual(len(moods),len(MOODS))
        self.assertEqual(len(poses),len(POSES))
    def test_all_svg(self):
        paths=list((ROOT/'skill/assets/svg').glob('*.svg'))
        self.assertGreaterEqual(len(paths),200)
        for p in paths:
            with self.subTest(svg=p.stem):
                self.assertTrue(build_element({"type":"svg","name":p.stem,"x":100,"y":200,"w":200},THEMES["vi"],random.Random(1)).strokes)
    def test_all_scenes(self):
        self.assertGreaterEqual(len(SCENES),30)
        for name in SCENES:
            with self.subTest(scene=name):
                self.assertTrue(build_element({"type":"scene","name":name,"x":100,"y":200,"w":840,"h":200},THEMES["vi"],random.Random(1)).strokes)
    def test_all_motions_and_keyframe(self):
        for motion in MOTIONS:
            for t in (.0,.25,.7,1.6,3.1):
                spec=motion_spec(dict(BASE,motion=motion),t)
                self.assertTrue(build_element(spec,THEMES["vi"],random.Random(1)).strokes)
        spec=motion_spec(dict(BASE,motion="idle",keyframes=[{"at":.5,"mood":"sad","pose":"think"}]),1)
        self.assertEqual(spec["mood"],"sad")
        self.assertEqual(spec["pose"],"think")
    def test_frames_and_motion(self):
        for frame in ("9x16","4x5","16x9","9x16_full"):
            shot={"theme":"vi","frame":frame,"elements":[dict(BASE,motion="wave",camera="zoom_in")]}
            theme,fonts,elems=build_shot(shot)
            tl={"total":4,"items":[{"i":0,"start":0,"dur":.2}]}
            a=compose_frame(shot,tl,theme,fonts,elems,[],.5,1)
            b=compose_frame(shot,tl,theme,fonts,elems,[],.8,1)
            self.assertEqual(a.size,safe_area.FRAMES[frame]["size"])
            self.assertNotEqual(a.tobytes(),b.tobytes())
    def test_legacy(self):
        s=dict(BASE);s.pop("style");s.pop("hair")
        s.update(mood="happy",arms="hold",prop="phone")
        element=build_element(s,THEMES["vi"],random.Random(1))
        self.assertTrue(element.strokes)
        shot={"theme":"vi","elements":[s]}
        timeline=build_timeline(shot,{"duration":5,"words":[]})
        self.assertGreater(timeline["total"],0)

if __name__=="__main__": unittest.main()
