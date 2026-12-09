import unittest
from cleanup_review import build_queue
class TestReview(unittest.TestCase):
    def test_protection(self):
        t=[{"name":"model","bytes":10,"complete":True,"policy":"protected-model"},
           {"name":"cache","bytes":20,"complete":False,"policy":"managed-cache"}]
        result=build_queue(t,None)
        self.assertEqual([x["name"] for x in result],["cache"])
        self.assertIsNone(result[0]["reclaimable_bytes"])
        self.assertTrue(result[0]["approval_required"])
    def test_duplicate_is_not_savings(self):
        r=build_queue([],{"group_count":1,"logical_duplicate_bytes":100,"partial":True})
        self.assertEqual(r[0]["observed_bytes"],100)
        self.assertFalse(r[0]["complete"])
        self.assertIsNone(r[0]["reclaimable_bytes"])

