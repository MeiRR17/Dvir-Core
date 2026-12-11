import unittest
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
    def test_read_only_catalog(self):
        result=m.respond({"id":1,"method":"tools/list"})["result"]
        self.assertEqual([t["name"] for t in result["tools"]],["project_status"])
        self.assertIn("error",m.respond({"id":2,"method":"tools/call","params":{"name":"execute"}}))
if __name__=="__main__":unittest.main()
