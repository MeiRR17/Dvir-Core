import unittest
from evidence import audit
class EvidenceTests(unittest.TestCase):
    def fixture(self):
        return {"tasks":[{"id":"A0-01","status":"accepted","evidence":{"commit":"abcdef0","tests":"fixture","limitation":"fixture limit"}},{"id":"A0-02","status":"partial"}]}
    def test_valid(self):self.assertEqual(audit(self.fixture(),check_commit=lambda r:True),["A0-01"])
    def test_missing(self):
        d=self.fixture();del d["tasks"][0]["evidence"]["limitation"]
        with self.assertRaises(ValueError):audit(d,check_commit=lambda r:True)
    def test_unreachable(self):
        with self.assertRaises(ValueError):audit(self.fixture(),check_commit=lambda r:False)
    def test_invalid_ref(self):
        d=self.fixture();d["tasks"][0]["evidence"]["commit"]="--all"
        with self.assertRaises(ValueError):audit(d,check_commit=lambda r:True)
