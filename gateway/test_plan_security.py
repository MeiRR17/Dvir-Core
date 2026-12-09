import json,tempfile,unittest,pathlib
from unittest.mock import patch
import runtime as r
import plans as p
class PlanSecurity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.tmp.name)
        self.patch=patch.object(r,"ROOT",self.root);self.patch.start();r.setup()
        self.plan={"goal":"Fixture","steps":[{"id":i,"action":"Read only","dependencies":[],"acceptance_tests":["test"],"expected_files":[],"rollback":"none"} for i in ("S1","S2")]}
        self.d=p.plan_create(self.plan,"planner","synthetic");self.pid=self.d["plan_id"]
    def tearDown(self):
        self.patch.stop();self.tmp.cleanup()
    def approved(self):
        p.plan_review(self.pid,"reviewer","accepted","Fixture review")
        return p.plan_approve(self.pid,self.d["plan_hash"],"Fixture ledger note")
    def test_approval_does_not_grant_execution(self):
        with patch("subprocess.Popen") as process:
            self.assertEqual(self.approved()["approval_scope"],"ledger_only")
            p.plan_claim(self.pid,"S1","fixture")
            process.assert_not_called()
    def test_record_identity_and_review_hash(self):
        path,_=p.paths(self.pid)
        d=self.approved();d["review"]["plan_hash"]="wrong";path.write_text(json.dumps(d))
        with self.assertRaises(ValueError):p.plan_next(self.pid)
        d["review"]["plan_hash"]=d["plan_hash"];d["plan_id"]="wrong";path.write_text(json.dumps(d))
        with self.assertRaises(ValueError):p.plan_get(self.pid)
    def test_record_symlink(self):
        path,_=p.paths(self.pid);outside=self.root/"outside";outside.write_text(path.read_text())
        path.unlink();path.symlink_to(outside)
        with self.assertRaises(OSError):p.plan_get(self.pid)
    def test_lock_symlink(self):
        _,lock=p.paths(self.pid);lock.unlink();outside=self.root/"outside";outside.write_text("unchanged");lock.symlink_to(outside)
        with self.assertRaises(OSError):p.plan_get(self.pid)
        self.assertEqual(outside.read_text(),"unchanged")
    def test_blocked_sibling_can_record_result(self):
        self.approved()
        p.plan_claim(self.pid,"S1","fixture");p.plan_claim(self.pid,"S2","fixture")
        p.plan_finish_step(self.pid,"S1","failed",{"test":"fixture failure"})
        result=p.plan_finish_step(self.pid,"S2","done",{"test":"fixture pass"})
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["steps"]["S2"]["status"],"done")
        self.assertEqual(p.plan_next(self.pid)["ready"],[])
    def test_evidence_bounded(self):
        self.approved();p.plan_claim(self.pid,"S1","fixture")
        with self.assertRaises(ValueError):p.plan_finish_step(self.pid,"S1","failed",{str(i):"fixture" for i in range(21)})
