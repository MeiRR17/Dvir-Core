import unittest
from coordination import annotate
from agent_queue import recommend

def plan(pid, project="a", status="pending", agent=None):
    return {"id":pid,"project":project,"status":"approved","resume_metadata":{"plan_hash":"h"},
            "step_details":[{"id":"s","status":status,"assignment":{"agent":agent}}],
            "next_actions":[{"step_id":"s","reason":"ready"}]}

class CoordinationTests(unittest.TestCase):
    def test_case_and_directory_overlap(self):
        a,b,c=plan("a"),plan("b",status="running"),plan("c","different")
        annotate([a,b,c],{("a","s"):["Src"],("b","s"):["src/main.py"],("c","s"):["src/main.py"]})
        self.assertEqual(a["step_details"][0]["coordination"]["conflicts"],[
            {"plan_id":"b","step_id":"s","status":"running","assigned":False}])
        self.assertEqual(c["step_details"][0]["coordination"]["conflicts"],[])
        self.assertEqual(recommend([a,b,c])["ready_unassigned"],2)
        self.assertEqual(recommend([a,b,c])["conflict_deferred"],1)
    def test_parallel_recommendations_avoid_overlap(self):
        a,b=plan("a"),plan("b")
        annotate([a,b],{("a","s"):["same.py"],("b","s"):["same.py"]})
        q=recommend([a,b])
        self.assertEqual(len(q["recommendations"]),1)
        self.assertEqual(q["conflict_deferred"],1)
    def test_no_scope_is_not_a_certification(self):
        a=plan("a")
        annotate([a],{})
        self.assertEqual(a["step_details"][0]["coordination"]["declared_paths"],0)

if __name__=="__main__":unittest.main()
