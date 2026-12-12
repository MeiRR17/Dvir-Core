import unittest
import tempfile
from pathlib import Path
from unittest import mock
import plans
import runtime
from project_briefs import briefs
import shared_status_mcp as m
class BriefsTests(unittest.TestCase):
    def test_unknown_is_not_zero_progress(self):
        snapshot={"project_overview":[{"project":"a","plans":0,"steps":0,"done":0,"running":0,"failed":0}],
                  "continuity":[{"project":"a","state":"no_visible_plan"}],"quality_gates":{"projects":[]},"evidence":{"state":"not_initialized"}}
        row=briefs(snapshot)["projects"][0]
        self.assertEqual(row["state"],"no_visible_plan")
        self.assertIsNone(row["quality_blockers"])
        self.assertFalse(row["model_generated"])
        self.assertFalse(row["execution_authorized"])
        self.assertIn("roadmap",row["next_action"])
    def test_ready(self):
        snapshot={"project_overview":[{"project":"a","plans":1,"steps":2,"done":1,"running":0,"failed":0}],
                  "continuity":[{"project":"a","state":"ready","plan_id":"p","step_id":"s"}],
                  "quality_gates":{"projects":[{"project":"a","counts":{"blocker":1}}]},"evidence":{"state":"available"}}
        row=briefs(snapshot)["projects"][0]
        self.assertEqual((row["plan_id"],row["step_id"],row["quality_blockers"]),("p","s",1))
    def test_coordination_catalog(self):
        result=m.respond({"id":1,"method":"tools/list"})["result"]
        self.assertEqual([t["name"] for t in result["tools"]],["project_status","shared_steps","assign_shared_step","delegated_inbox","delegated_task","delegated_report"])
        self.assertIn("error",m.respond({"id":2,"method":"tools/call","params":{"name":"execute"}}))
    def test_shared_assignment_revisions_and_scope(self):
        spec={"goal":"synthetic shared task","steps":[{"id":"step","action":"fixture","dependencies":[],"acceptance_tests":["test"],"expected_files":[],"rollback":"none"}]}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(runtime,"ROOT",Path(tmp)/"state"):
            record=plans.plan_create(spec,"fixture","synthetic")
            args={"project":"synthetic","plan_id":record["plan_id"],"step_id":"step","agent":"codex","expected_revision":None,"expected_plan_hash":record["plan_hash"]}
            first=m.assign_shared_step(args)
            self.assertFalse(first["execution_authorized"])
            self.assertFalse(first["identity_verified"])
            with self.assertRaises(ValueError):m.assign_shared_step(args)
            second=dict(args,agent="claude",expected_revision=first["assignment"]["revision"])
            with self.assertRaises(ValueError):m.assign_shared_step(dict(second,project="other"))
            next_result=m.assign_shared_step(second)
            final=m.assign_shared_step(dict(second,agent="chatgpt",expected_revision=next_result["assignment"]["revision"]))
            stored=plans.plan_get(record["plan_id"])
            self.assertEqual(stored["steps"]["step"]["assignment"]["agent"],"chatgpt")
            self.assertEqual(stored["steps"]["step"]["status"],"pending")
            self.assertEqual(stored["status"],"draft")
    def test_step_metadata_only(self):
        data={"plans":[{"id":"p","project":"a","status":"draft","resume_metadata":{"plan_hash":"a"*64},"step_details":[{"id":"s","status":"pending","assignment":{"agent":"codex","revision":"r"},"private":"not exported"}],"next_actions":[{"step_id":"s","reason":"review_required"}]}]}
        with mock.patch.object(m,"read_snapshot",return_value=data):
            row=m.shared_steps({"agent":"codex"})["steps"][0]
            self.assertEqual(row["reason"],"review_required")
            self.assertNotIn("private",row)
            self.assertEqual(m.shared_steps({"agent":"claude"})["steps"],[])
if __name__=="__main__":unittest.main()
