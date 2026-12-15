import copy
import tempfile
import unittest
from pathlib import Path
from resource_intelligence import VERSION,Router,route,dashboard_view

NOW=100000
def fixture():
    task={"id":"test-1","project":"fixture","capability":"coding","data_class":"synthetic","extra_spend_usd":0}
    worker={"id":"worker-a","authorized":True,"available":True,"observed_at":NOW,
            "cpu_busy_percent":20,"memory_free_percent":70,"disk_free_bytes":100*1024**3,
            "capabilities":["coding"],"data_classes":["synthetic"]}
    provider={"id":"codex","authorized":True,"auth_mode":"subscription","observed_at":NOW,
              "billing_observed_at":NOW,"extra_billing_disabled":True,"quota_pool_id":"codex",
              "capabilities":["coding"],"data_classes":["synthetic"]}
    approval={"approved":True,"project":"fixture","worker":"worker-a","provider":"codex",
              "capability":"coding","data_class":"synthetic","expires_at":NOW+900,"extra_spend_usd":0}
    registry={"schema_version":VERSION,"workers":[worker],"providers":[provider],"approvals":[approval]}
    usage={"schema_version":"usage.v1","observations":[{"provider":"codex","scope":"account","source":"codex_app_server",
        "quota_pool_id":"codex","metric":"used_percent","unit":"percent","evidence":"quota",
        "observed_at":NOW,"window_minutes":m,"window_end":NOW+900,"value":25} for m in (300,10080)]}
    return task,registry,usage

class RouterTests(unittest.TestCase):
    def test_eligible(self):
        t,r,u=fixture();self.assertEqual(route(t,r,u,NOW)["status"],"eligible")
    def test_policy_blocks(self):
        for obj,key,val in (("worker","authorized",False),("worker","disk_free_bytes",0),
                ("worker","observed_at",NOW-121),("worker","memory_free_percent",None),
                ("provider","extra_billing_disabled",None),("provider","auth_mode","apiKey"),
                ("provider","billing_observed_at",NOW-301),("approval","expires_at",NOW),
                ("approval","project","other"),("task","extra_spend_usd",1)):
            with self.subTest(obj=obj,key=key):
                t,r,u=fixture();target={"worker":r["workers"][0],"provider":r["providers"][0],"approval":r["approvals"][0],"task":t}[obj]
                target[key]=val;self.assertEqual(route(t,r,u,NOW)["status"],"blocked")
    def test_quota_blocks(self):
        for key,val in (("value",100),("value",None),("window_end",NOW),("source","ccusage"),("observed_at",NOW-301),("evidence","hypothetical")):
            t,r,u=fixture();u["observations"][0][key]=val
            self.assertEqual(route(t,r,u,NOW)["status"],"blocked")
        t,r,u=fixture();u["observations"].pop()
        self.assertEqual(route(t,r,u,NOW)["status"],"blocked")
    def test_durable_one_job(self):
        t,r,u=fixture()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"router.sqlite";a=Router(path)
            first=a.reserve(t,r,u,NOW);self.assertEqual(first["status"],"reserved")
            self.assertFalse(a.release(first["lease"]))
            a.close();b=Router(path)
            try:
                self.assertEqual(b.reserve({**t,"id":"test-2"},r,u,NOW)["reason"],"concurrency_limit")
                self.assertTrue(b.release(first["lease"],True))
                self.assertEqual(b.reserve(t,r,u,NOW)["reason"],"duplicate_task")
                self.assertEqual(b.reserve({**t,"id":"test-2"},r,u,NOW)["status"],"reserved")
            finally:b.close()
    def test_dashboard_no_raw(self):
        t,r,u=fixture();r["providers"][0]["secret"]="not exported"
        self.assertNotIn("not exported",str(dashboard_view(r,u,NOW)))
        self.assertFalse(dashboard_view(r,u,NOW+121)["workers"][0]["fresh"])
