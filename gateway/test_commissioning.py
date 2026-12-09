"""Offline regression suite for the actual installed Gateway."""
import pathlib, tempfile, unittest, uuid, json
from unittest.mock import patch
import runtime as r
import plans as p
import projects
import orchestrator as o
import workflow as w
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
    def test_chat_workflow_rejects_private_scope(self):
        with self.assertRaises(ValueError):w.workflow_plan("synthetic","test","","private")
    def test_chat_workflow_requires_billing(self):
        with patch.object(r,"agent_prompt") as prompt:
            self.assertEqual(w.workflow_plan("synthetic","test","","synthetic")["stage"],"billing")
            prompt.assert_not_called()
    def test_chat_workflow_review_does_not_grant_execution(self):
        a={"status":"completed","observed_models":["claude-opus-5-5"],"task_id":"fixture","result":json.dumps(self.plan)}
        b={"status":"completed_model_unverified","task_id":"fixture-review","native_turn_context":{"provider":"openai","turn":{"model":"gpt-6.2-astra"},"reroute_event":False},"result":json.dumps({"decision":"accepted","findings":"fixture"})}
        with patch.object(r,"billing",return_value=True),patch.object(r,"agent_prompt",side_effect=[a,b]):
            result=w.workflow_plan("synthetic","test","","synthetic")
        self.assertEqual(result["status"],"reviewed")
        self.assertEqual(p.plan_next(result["plan_id"])["ready"],[])
    def test_chat_workflow_invalid_review(self):
        a={"status":"completed","observed_models":["claude-opus-5-5"],"task_id":"fixture","result":json.dumps(self.plan)}
        b={"status":"completed_model_unverified","task_id":"fixture-review","native_turn_context":{"provider":"openai","turn":{"model":"gpt-6.2-astra"},"reroute_event":False},"result":"not JSON"}
        with patch.object(r,"billing",return_value=True),patch.object(r,"agent_prompt",side_effect=[a,b]):
            result=w.workflow_plan("synthetic","test","","synthetic")
        self.assertEqual(result["status"],"invalid_review")
        self.assertEqual(p.plan_get(result["plan_id"])["status"],"draft")
    def test_planner_descriptive_extensions(self):
        step=self.plan["steps"][0]
        step["commands"]=["echo example"]
        step["on_failure"]="Stop and report"
        normalized=w.normalize_plan(self.plan)
        self.assertEqual(set(normalized["steps"][0]),p.FIELDS)
        self.assertIn("echo example",normalized["steps"][0]["action"])
        self.assertIn("Stop and report",normalized["steps"][0]["action"])
        step["unexpected"]=True
        with self.assertRaises(ValueError):w.normalize_plan(self.plan)
if __name__=="__main__":unittest.main()
