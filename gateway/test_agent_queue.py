import unittest
from agent_queue import recommend

def plan(status="approved",reason="ready",agent=None,step_status="pending",count=1):
    return {"project":"example","id":"p","status":status,"resume_metadata":{"plan_hash":"h"},
            "step_details":[{"id":str(i),"status":step_status,"assignment":{"agent":agent,"revision":"r"}} for i in range(count)],
            "next_actions":[{"step_id":str(i),"reason":reason} for i in range(count)]}

class QueueTests(unittest.TestCase):
    def test_balance(self):
        result=recommend([plan(count=6)])
        self.assertEqual(result["projected_load"],{"chatgpt":2,"claude":2,"codex":2})
        self.assertFalse(result["execution_authorized"])
    def test_preserve_existing_assignment(self):
        result=recommend([plan(agent="chatgpt",count=2),plan()])
        self.assertEqual(result["recommendations"][0]["agent"],"claude")
        self.assertEqual(result["recommendations"][0]["expected_revision"],"r")
    def test_blocked_and_running_not_recommended(self):
        self.assertFalse(recommend([plan(reason="review_required"),plan(step_status="running")])["recommendations"])

if __name__=="__main__":unittest.main()
