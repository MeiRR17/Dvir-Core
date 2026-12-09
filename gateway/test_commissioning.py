"""Offline regression suite for the actual installed Gateway."""
import pathlib, tempfile, unittest, uuid
from unittest.mock import patch
import runtime as r
import plans as p
import projects
import orchestrator as o
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patch=patch.object(r,"ROOT",pathlib.Path(self.tmp.name))
        self.patch.start();r.setup()
        self.plan={"goal":"Regression","steps":[
          {"id":"S1","action":"Read only","dependencies":[],"acceptance_tests":["policy_tests"],"expected_files":[],"rollback":"none"},
          {"id":"S2","action":"Check","dependencies":["S1"],"acceptance_tests":["compile_gateway","workflow_tests"],"expected_files":[],"rollback":"none"}]}
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def test_approval_and_dependencies(self):
        d=p.plan_create(self.plan,"planner","Dvir-Core");i=d["plan_id"]
        with self.assertRaises(ValueError):p.plan_claim(i,"S1","executor")
        with self.assertRaises(ValueError):p.plan_review(i,"planner","accepted","self")
        p.plan_review(i,"reviewer","accepted","independent")
        with self.assertRaises(ValueError):p.plan_approve(i,"wrong","authorization")
        p.plan_approve(i,d["plan_hash"],"test")
        with self.assertRaises(ValueError):p.plan_claim(i,"S2","executor")
        p.plan_claim(i,"S1","executor")
        with self.assertRaises(ValueError):p.plan_finish_step(i,"S1","done",{"wrong":"pass"})
        p.plan_finish_step(i,"S1","done",{"policy_tests":"observed pass"})
        self.assertEqual([x["id"] for x in p.plan_next(i)["ready"]],["S2"])
        p.plan_claim(i,"S2","executor")
        self.assertEqual(p.plan_finish_step(i,"S2","done",{"compile_gateway":"observed pass","workflow_tests":"observed pass"})["status"],"completed")
    def test_rejected_review(self):
        d=p.plan_create(self.plan,"planner","Dvir-Core");i=d["plan_id"]
        p.plan_review(i,"reviewer","changes_required","fix")
        with self.assertRaises(ValueError):p.plan_approve(i,d["plan_hash"],"test")
    def test_scope(self):
        with self.assertRaises(ValueError):projects.audit_root("../Music")
        with self.assertRaises(ValueError):projects.audit_root("Music")
        self.assertEqual(projects.audit_root("Dvir-Core").name,"Dvir-Core")
    def test_fixed_executor(self):
        self.assertEqual(o.check_plan(self.plan),self.plan)
        self.plan["steps"][0]["acceptance_tests"]=["shell"]
        with self.assertRaises(ValueError):o.check_plan(self.plan)
        with self.assertRaises(ValueError):o.execute_check("shell")
    def test_review_metadata(self):
        d={"status":"completed_model_unverified","native_turn_context":{"provider":"openai","turn":{"model":"gpt-6.2-astra"},"reroute_event":False}}
        self.assertTrue(o.trusted_review(d))
        d["native_turn_context"]["reroute_event"]=True
        self.assertFalse(o.trusted_review(d))
    def test_path_traversal(self):
        self.plan["steps"][0]["expected_files"]=["../outside"]
        with self.assertRaises(ValueError):p.validate_plan(self.plan)
    def test_billing_unknown(self):
        self.assertFalse(r.billing("claude"))
if __name__=="__main__":unittest.main()
