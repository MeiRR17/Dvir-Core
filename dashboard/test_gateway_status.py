import json,tempfile,unittest,uuid
from pathlib import Path
from gateway_status import summarize,worker_ids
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
            self.assertEqual(r["provider_summary"]["codex"]["unverified"],1)
    def test_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(summarize(Path(tmp)/"missing"))
    def test_model_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for i,(status,observed) in enumerate([("completed",["claude-opus-5-5"]),("completed",[]),("completed_model_unverified",["claude-opus-5-5"])]):
                (p/(str(i)+".json")).write_text(json.dumps({"provider":"claude","status":status,"requested_model":"claude-opus-5-5","observed_models":observed}))
            a=summarize(p)["provider_summary"]["claude"]
            self.assertEqual((a["verified"],a["unverified"]),(1,2))
    def test_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tid=str(uuid.uuid4());p=Path(tmp)
            (p/(tid+".json")).write_text(json.dumps({"task_id":tid,"status":"running","started_at":100,"provider":"codex"}))
            a=summarize(p,{tid},now=500)["activity"]
            self.assertEqual((a["recorded_active"],a["worker_observed"],a["overdue"]),(1,1,1))
            self.assertEqual(summarize(p,set(),now=500)["activity"]["unconfirmed"],1)
            self.assertIsNone(summarize(p,None,now=500)["activity"]["worker_observed"])
    def test_worker_identity(self):
        tid=str(uuid.uuid4());script=Path("/tmp/gateway/jobs.py")
        self.assertEqual(worker_ids(f"501 /usr/bin/python3 {script} worker {tid}\n",501,script),{tid})
        self.assertEqual(worker_ids(f"502 /usr/bin/python3 {script} worker {tid}\n501 python /tmp/unrelated.py worker {tid}",501,script),set())
    def test_unknown_fields_not_forwarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"a.json").write_text(json.dumps({"provider":"PRIVATE","status":"SECRET","requested_model":"TOKEN","observed_models":["PRIVATE"],"started_at":"PRIVATE"}))
            r=summarize(p)
            self.assertEqual(r["status_counts"],{"unknown":1})
            self.assertNotIn("PRIVATE",str(r));self.assertNotIn("SECRET",str(r));self.assertNotIn("TOKEN",str(r))

    def test_recovery_requires_queued_identity_and_process_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"tasks";root.mkdir();tid=str(uuid.uuid4())
            record={"task_id":tid,"status":"running","provider":"codex","started_at":100,"execution_kind":"queued_worker"}
            p=root/(tid+".json");p.write_text(json.dumps(record))
            self.assertEqual(summarize(root,set(),now=500)["activity"]["recovery_review_required"],1)
            self.assertEqual(summarize(root,None,now=500)["activity"]["recovery_review_required"],0)
            self.assertEqual(summarize(root,{tid},now=500)["activity"]["recovery_review_required"],0)
            p.write_text(json.dumps({**record,"execution_kind":"synchronous"}))
            self.assertEqual(summarize(root,set(),now=500)["activity"]["recovery_review_required"],0)
            self.assertEqual(summarize(root,set(),now=500)["recent"][0]["recovery_observation"],"overdue_unconfirmed")
