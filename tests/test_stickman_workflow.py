import importlib.util,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
REPO=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("workflow_runner",REPO/"workflow/run.py")
wf=importlib.util.module_from_spec(spec);spec.loader.exec_module(wf)
class WorkflowQA(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory()
    self.root=patch.object(wf,"ROOT",Path(self.tmp.name));self.root.start()
    self.env=patch.dict("os.environ",{"STICKMAN_WORKFLOW_SNAPSHOT":""});self.env.start()
 def tearDown(self):self.env.stop();self.root.stop();self.tmp.cleanup()
 def test_idempotency_and_gate(self):
    with wf.state() as d:
        self.assertTrue(wf.add(d,"x","First"))
        self.assertFalse(wf.add(d,"x","Duplicate"))
    self.assertRaises(ValueError,wf.transition,"x",["approved"],"rendering")
    wf.transition("x",["research"],"script_review")
    wf.transition("x",["script_review"],"approved")
    wf.transition("x",["approved"],"rendering")
    self.assertRaises(ValueError,wf.transition,"x",["video_review"],"ready_to_publish")
 def test_seed_packet_valid(self):
    with wf.state() as d:wf.add(d,"bank-account-rental","Test")
    wf.submit("bank-account-rental",REPO/"workflow/examples/bank-account-rental.json")
    with wf.state() as d:self.assertEqual(d["jobs"]["bank-account-rental"]["status"],"script_review")
 def test_fixed_voice(self):
    self.assertEqual(wf.SETTINGS["narration"]["voice"],"vi-giong-ke-chuyen-thoi-su")
    self.assertEqual(wf.SETTINGS["short_max_seconds"],180)
    self.assertEqual(wf.SETTINGS["publication"],"manual_approval")
if __name__=="__main__":unittest.main()
