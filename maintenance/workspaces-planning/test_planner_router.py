import unittest
from unittest.mock import Mock
from planner_router import select,consult,MODELS

class RouterTests(unittest.TestCase):
    def q(self,**changes):
        return dict({"source":"native app-server","checked_at":100,"auth":"chatgpt","plan":"plus","credits_present":False,"ordinary_usage_allowed":True,"quota_exhausted":False,"used_percent":[21,18]},**changes)
    def route(self,q,**kw):
        return select(q,**dict({"codex_billing":True,"claude_billing":True,"now":100},**kw))
    def test_primary(self):
        self.assertEqual(self.route(self.q())["provider"],"codex")
        self.assertEqual(self.route(self.q())["effort"],"high")
    def test_exhaustion_both_windows(self):
        for w in ([100,21],[21,100]):
            result=self.route(self.q(used_percent=w,quota_exhausted=True,ordinary_usage_allowed=False))
            self.assertEqual((result["provider"],result["model"],result["effort"]),("claude",MODELS["claude"],"high"))
    def test_reserve_is_not_exhaustion(self):
        self.assertEqual(self.route(self.q(used_percent=[95,18],quota_exhausted=True))["status"],"blocked")
    def test_invalid_evidence(self):
        for q in (None,{},self.q(checked_at=0),self.q(checked_at=101),self.q(used_percent=[None,20]),self.q(used_percent=[True,100]),self.q(credits_present=True),self.q(auth="api"),self.q(plan="unknown"),self.q(quota_exhausted=True),self.q(ordinary_usage_allowed=False)):
            self.assertEqual(self.route(q)["status"],"blocked")
    def test_billing(self):
        self.assertEqual(self.route(self.q(),codex_billing=False)["status"],"blocked")
        self.assertEqual(self.route(self.q(used_percent=[100,20],quota_exhausted=True),claude_billing=False)["status"],"blocked")
    def test_route_does_not_retry_failed_call(self):
        import time
        r=Mock();r.MODEL=MODELS;r.billing.return_value=True;r.agent_usage.return_value=self.q(checked_at=time.time());r.agent_prompt.return_value={"status":"failed","error":"TimeoutError"}
        result=consult(r,"public text","test")
        r.agent_prompt.assert_called_once_with("codex","public text","test","public","high")
        self.assertEqual(result["result"]["status"],"failed")
    def test_fallback_real_call_contract_mocked(self):
        import time
        r=Mock();r.MODEL=MODELS;r.billing.return_value=True;r.agent_usage.return_value=self.q(checked_at=time.time(),used_percent=[100,20],quota_exhausted=True,ordinary_usage_allowed=False)
        r.agent_prompt.return_value={"status":"completed"}
        consult(r,"public text","test")
        r.agent_prompt.assert_called_once_with("claude","public text","test","public","high")
    def test_private_denied(self):
        r=Mock()
        with self.assertRaises(ValueError):consult(r,"private","test","private")
        r.agent_prompt.assert_not_called()
    def test_model_mismatch_denied(self):
        import time
        r=Mock();r.MODEL={"codex":"other"};r.billing.return_value=True;r.agent_usage.return_value=self.q(checked_at=time.time())
        self.assertEqual(consult(r,"text","test")["status"],"blocked")
        r.agent_prompt.assert_not_called()
if __name__=="__main__":unittest.main()
