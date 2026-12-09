import unittest
from gateway_probe import clean
class TestProbe(unittest.TestCase):
    def test_fresh(self):
        d=clean({},{"source":"native app-server","checked_at":100,"used_percent":[12,14],"credits_present":False,"ordinary_usage_allowed":True},{},110)
        self.assertEqual(d["codex_quota"]["used_percent"],[12,14])
        self.assertIs(d["codex_quota"]["credits_present"],False)
        self.assertEqual(d["claude_quota"]["status"],"unknown")
    def test_stale(self):
        d=clean({},{"source":"native app-server","checked_at":100,"used_percent":[12,14]},{},161)
        self.assertEqual(d["codex_quota"]["status"],"unknown")
        self.assertEqual(d["codex_quota"]["used_percent"],[None,None])
    def test_sanitize(self):
        d=clean({"providers":{"claude":{"version":"SECRET","auth":{"ok":True,"method":"SECRET","email":"PRIVATE"}}}},{"source":"native app-server","checked_at":100,"used_percent":[-2,101]},{},110)
        self.assertNotIn("SECRET",str(d));self.assertNotIn("PRIVATE",str(d))
        self.assertEqual(d["codex_quota"]["used_percent"],[None,None])
