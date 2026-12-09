import unittest
from unittest.mock import patch
import model_lifecycle as m
class ModelLifecycleTests(unittest.TestCase):
    def test_busy_refused_before_embedding(self):
        with patch.object(m,"snapshot",return_value={"available":True,"commissioned_digest_present":True,"loaded":[{}]}),patch.object(m,"request") as req:
            with self.assertRaises(ValueError):m.warm()
            req.assert_not_called()
    def test_wrong_digest_refused(self):
        with patch.object(m,"snapshot",return_value={"available":True,"commissioned_digest_present":False,"loaded":[]}),patch.object(m,"request") as req:
            with self.assertRaises(ValueError):m.warm()
            req.assert_not_called()
    def test_release_changed_lease_no_mutation(self):
        row={"name":m.MODEL,"digest":m.DIGEST,"expires_at":"2026-12-10T02:00:00+02:00"}
        with patch.object(m,"request",return_value={"models":[row]}) as req:
            with self.assertRaises(ValueError):m.release({"expires_at":"old"})
            req.assert_called_once_with("/api/ps")
    def test_release_idle(self):
        with patch.object(m,"request",return_value={"models":[]}):
            self.assertEqual(m.release({})["status"],"released")
    def test_reject_endpoints(self):
        with self.assertRaises(ValueError):m.request("/api/pull",{})
    def test_projection(self):
        row={"name":m.MODEL,"digest":m.DIGEST,"size":100,"size_vram":90,"context_length":1024,"secret":"PRIVATE"}
        r=m.rows({"models":[row]},True)[0]
        self.assertEqual(r["resident_reported_bytes"],90);self.assertNotIn("PRIVATE",str(r))
