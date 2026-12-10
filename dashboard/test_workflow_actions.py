import tempfile,unittest,subprocess,fcntl
from pathlib import Path
import workflow_actions as w
class WorkflowTests(unittest.TestCase):
    def test_fixed_parse(self):
        w.parse('{"action":"run","workflow":"dashboard-health"}')
        for x in ('{"action":"run","workflow":"other"}','{"action":"run","workflow":"dashboard-health","command":"ls"}','{"action":"run","action":"run","workflow":"dashboard-health"}'):
            with self.assertRaises(ValueError):w.parse(x)
    def test_audit(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d);a=w.perform(root,lambda *x:0);b=w.perform(root,lambda *x:1)
            self.assertEqual([x["status"] for x in w.read(root)],["succeeded","failed"])
            self.assertNotEqual(a["run_id"],b["run_id"])
    def test_timeout(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            def fail(*x):raise subprocess.TimeoutExpired("fixture",1)
            self.assertEqual(w.perform(Path(d),fail)["status"],"timed-out")
    def test_concurrent_refused(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d)
            with (root/"workflow-action.lock").open("a") as f:
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):w.perform(root,lambda *x:0)
    def test_interrupted_previous(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d);w.save(root,[{"workflow":w.KEY,"status":"running"}])
            w.perform(root,lambda *x:0)
            self.assertEqual(w.read(root)[0]["status"],"interrupted")
