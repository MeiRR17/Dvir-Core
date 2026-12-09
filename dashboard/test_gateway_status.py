import json,tempfile,unittest
from pathlib import Path
from gateway_status import summarize
class TestGatewayStatus(unittest.TestCase):
    def test_private_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"task.json").write_text(json.dumps({"provider":"codex","status":"completed","prompt":"PRIVATE","task_id":"SECRET"}))
            (p/"invalid.json").write_text("{")
            r=summarize(p)
            self.assertEqual(r["sampled"],1)
            self.assertEqual(r["skipped"],1)
            self.assertEqual(r["status_counts"],{"completed":1})
            self.assertNotIn("PRIVATE",str(r))
            self.assertNotIn("SECRET",str(r))
    def test_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(summarize(Path(tmp)/"missing"))
