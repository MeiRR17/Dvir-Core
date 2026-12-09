import unittest
from cleanup_review import build_queue,protection
class TestReview(unittest.TestCase):
    def test_protection(self):
        t=[{"name":"ollama","bytes":10,"complete":True,"policy":"protected-model"},
           {"name":"uv","bytes":20,"complete":False,"policy":"managed-cache"}]
        result=build_queue(t,None)
        self.assertEqual([x["name"] for x in result],["uv"])
        self.assertIsNone(result[0]["reclaimable_bytes"])
        self.assertTrue(result[0]["approval_required"])
    def test_duplicate_is_not_savings(self):
        r=build_queue([],{"group_count":1,"logical_duplicate_bytes":100,"partial":True})
        self.assertEqual(r[0]["observed_bytes"],100)
        self.assertFalse(r[0]["complete"])
        self.assertIsNone(r[0]["reclaimable_bytes"])

    def test_policy_tampering_and_unknown(self):
        t=[{"name":"ollama","bytes":10,"complete":True,"policy":"managed-cache"},
           {"name":"unknown","bytes":20,"complete":True,"policy":"managed-cache"}]
        self.assertEqual(build_queue(t,None),[])
        self.assertEqual(len(protection(t)),2)
    def test_no_reclaimable_claim(self):
        q=build_queue([{"name":"exports","policy":"production-review","bytes":100,"complete":True}],None)
        self.assertEqual(q[0]["measurement"],"allocated")
        self.assertTrue(q[0]["backup_required"])
        self.assertIsNone(q[0]["reclaimable_bytes"])
