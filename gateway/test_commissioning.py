"""Offline regression suite for the actual installed Gateway."""
import pathlib, tempfile, unittest, uuid, json
from unittest.mock import patch
import runtime as r
import plans as p
import projects
import orchestrator as o
import workflow as w
import context_grants as cg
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
    def test_blocked_planner_no_plan_created(self):
        with patch.object(r,"billing",return_value=True),patch.object(r,"agent_prompt",return_value={"status":"blocked","reasons":["quota"]}) as prompt,patch.object(p,"plan_create") as create:
            out=w.workflow_plan("synthetic","test","","synthetic")
        self.assertEqual((out["status"],out["stage"]),("blocked","planner"))
        prompt.assert_called_once();create.assert_not_called()
    def test_blocked_reviewer_preserves_draft(self):
        a={"status":"completed","observed_models":["claude-opus-5-5"],"task_id":"fixture","result":json.dumps(self.plan)}
        b={"status":"blocked","reasons":["quota"],"native_turn_context":{"provider":"openai","turn":{"model":"gpt-6.2-astra"},"reroute_event":False}}
        self.assertFalse(o.trusted_review(b))
        with patch.object(r,"billing",return_value=True),patch.object(r,"agent_prompt",side_effect=[a,b]) as prompt,patch.object(p,"plan_approve") as approve:
            out=w.workflow_plan("synthetic","test","","synthetic")
        self.assertEqual((out["status"],out["stage"]),("blocked","reviewer"))
        self.assertEqual(prompt.call_count,2);approve.assert_not_called()
        self.assertEqual(p.plan_get(out["plan_id"])["status"],"draft")
        self.assertEqual(p.plan_next(out["plan_id"])["ready"],[])
    def test_scoped_grant(self):
        with patch.object(r,"agent_prompt") as call:
            with self.assertRaises(ValueError):cg.prepare("Dvir-Core","test",{".env":"fixture"})
            g=cg.prepare("Dvir-Core","test",{"example.py":"def f(): return 1"})
            with self.assertRaises(ValueError):cg.consume(g["grant_id"],"wrong","fixture")
            self.assertEqual(w.workflow_private_plan(g["grant_id"],g["digest"],"fixture")["stage"],"billing")
            call.assert_not_called()
        a={"status":"completed","observed_models":["claude-opus-5-5"],"task_id":"fixture","result":json.dumps(self.plan)}
        b={"status":"completed_model_unverified","task_id":"fixture-review","native_turn_context":{"provider":"openai","turn":{"model":"gpt-6.2-astra"},"reroute_event":False},"result":json.dumps({"decision":"accepted","findings":"fixture"})}
        with patch.object(r,"billing",return_value=True),patch.object(r,"agent_prompt",side_effect=[a,b]) as call:
            out=w.workflow_private_plan(g["grant_id"],g["digest"],"fixture approval only")
            self.assertEqual(out["status"],"reviewed")
            self.assertTrue(all(c.args[3]=="private_approved" for c in call.call_args_list))
            with self.assertRaises(ValueError):w.workflow_private_plan(g["grant_id"],g["digest"],"fixture")
            self.assertEqual(call.call_count,2)
        with self.assertRaises(ValueError):r.agent_prompt("claude","fixture","test","private_approved","low")
    def test_independent_billing_observation(self):
        import time
        d={"owner_confirmed":True,"claude":True,"codex":True,"recorded_at":time.time()-90000,
           "official_observations":{"claude":{"source":"official_usage_page","observed_at":time.time(),"credits_disabled":True,"auto_reload_disabled":True,"balance_zero":True}}}
        (r.ROOT/"billing-attestation.json").write_text(json.dumps(d))
        self.assertTrue(r.billing("claude"))
        self.assertFalse(r.billing("codex"))
        d["official_observations"]["claude"]["credits_disabled"]=False
        (r.ROOT/"billing-attestation.json").write_text(json.dumps(d))
        self.assertFalse(r.billing("claude"))
if __name__=="__main__":unittest.main()
