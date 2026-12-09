import json,hashlib,tempfile,unittest,uuid,time
from pathlib import Path
from plan_overview import snapshot
class PlanOverviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.pid=str(uuid.uuid4());self.path=self.root/(self.pid+".json")
        plan={"goal":"SECRET_GOAL","steps":[{"id":"S1","dependencies":[]},{"id":"S2","dependencies":["S1"]}]}
        h=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        self.record={"plan_id":self.pid,"plan":plan,"plan_hash":h,"planner":"SECRET_PLANNER","project":"PRIVATE_PROJECT",
                     "status":"executing","created_at":time.time(),"approval_scope":"ledger_only",
                     "review":{"reviewer":"SECRET_REVIEWER","decision":"accepted","plan_hash":h,"findings":"SECRET_FINDINGS"},
                     "steps":{"S1":{"status":"done","evidence":"SECRET_EVIDENCE"},"S2":{"status":"pending"}}}
    def tearDown(self):self.tmp.cleanup()
    def write(self):self.path.write_text(json.dumps(self.record))
    def test_projection(self):
        self.write();d=snapshot(self.root);r=d["recent"][0]
        self.assertEqual(r["ready"],1);self.assertEqual(r["project_class"],"other")
        self.assertEqual(r["step_counts"]["done"],1);self.assertEqual(r["approval_scope"],"ledger_only")
        self.assertNotIn("SECRET",str(d));self.assertNotIn("PRIVATE_PROJECT",str(d));self.assertNotIn(self.pid,str(d))
    def test_mismatched_review(self):
        self.record["review"]["plan_hash"]="wrong";self.write()
        self.assertEqual(snapshot(self.root)["skipped"],1)
    def test_mismatched_identity(self):
        self.record["plan_id"]=str(uuid.uuid4());self.write()
        self.assertEqual(snapshot(self.root)["skipped"],1)
    def test_symlink(self):
        outside=self.root/"outside";outside.write_text(json.dumps(self.record));self.path.symlink_to(outside)
        self.assertEqual(snapshot(self.root)["skipped"],1)
    def test_blocked_not_ready(self):
        self.record["status"]="blocked";self.write();self.assertEqual(snapshot(self.root)["recent"][0]["ready"],0)
