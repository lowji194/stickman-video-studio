import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app/backend'))
sys.path.insert(0,str(ROOT/'skill/scripts'))
from kinds.handdrawn.storyboard import character_errors,to_spec
def element(**kw):
    return {"type":"stick","cue":"","params":json.dumps(kw)}
class StoryboardQA(unittest.TestCase):
    def test_character_density(self):
        shots=[{"voice_text":"Minh đi làm.","elements":[]} for _ in range(5)]
        self.assertTrue(any("85%" in s for s in character_errors({"shots":shots})))
        for s in shots:s["elements"]=[element(character_id="minh",hair="short")]
        self.assertEqual(character_errors({"shots":shots}),[])
    def test_identity(self):
        shots=[{"voice_text":"Minh đi làm.","elements":[element(character_id="minh",hair=hair)]} for hair in ("short","long")]
        self.assertTrue(any("appearance" in s for s in character_errors({"shots":shots})))
    def test_enum_validation(self):
        with self.assertRaises(ValueError):to_spec(element(mood="not-a-mood"))
        with self.assertRaises(ValueError):to_spec(element(keyframes=[{"at":-1}]))
        self.assertEqual(to_spec(element(mood="worried",pose="think"))["style"],"story")
if __name__=="__main__":unittest.main()
