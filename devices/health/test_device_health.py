import pathlib
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/"router"))
import task_router as router
from device_health import HealthRegistry, Registration

PRO = "00000000-0000-4000-8000-000000000001"
AIR = "00000000-0000-4000-8000-000000000002"

class HealthTests(unittest.TestCase):
    def setUp(self):
        self.t = 1000
        self.h = HealthRegistry(lambda: self.t)
        for node, role in [(PRO,"home-server"),(AIR,"mobility")]:
            self.h.register(Registration(node, role, frozenset({"development"})))
        self.request = router.Request("development","Dvir-Core",frozenset({"git"}))

    def response(self, node=PRO, role="home-server", **kw):
        return {"node_id":node,"role":role,"capabilities":["git"],"projects":["Dvir-Core"],**kw}

    def probe(self, node=PRO, role="home-server", **kw):
        self.h.accept_probe(node,self.h.begin_probe(node),self.response(node,role,**kw),authenticated_peer_id=node)

    def state(self, node=PRO):
        return next(x["state"] for x in self.h.status() if x["node_id"]==node)

    def test_unknown_not_ready(self):
        self.assertEqual(self.state(),"unknown")
        self.assertEqual(self.h.route(self.request,router)["status"],"blocked")

    def test_fresh_probe_and_busy_unknown(self):
        self.probe()
        self.assertEqual(self.state(),"busy_unknown")
        self.h.set_busy(PRO,False)
        self.assertEqual(self.state(),"ready")
        self.assertEqual(self.h.route(self.request,router)["target_id"],PRO)

    def test_stale_and_clock_rollback(self):
        self.probe(); self.h.set_busy(PRO,False)
        self.t += 61
        self.assertEqual(self.state(),"stale")
        self.assertEqual(self.h.route(self.request,router)["status"],"blocked")
        self.t -= 100
        self.assertEqual(self.state(),"unknown")

    def test_disconnect_invalidates_probe_and_busy(self):
        self.probe(); self.h.set_busy(PRO,False)
        token = self.h.begin_probe(PRO)
        self.h.disconnect(PRO)
        self.assertEqual(self.state(),"disconnected")
        with self.assertRaises(ValueError): self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=PRO)
        self.probe()
        self.assertEqual(self.state(),"busy_unknown")

    def test_wrong_authenticated_peer(self):
        token = self.h.begin_probe(PRO)
        with self.assertRaises(ValueError): self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=AIR)
        self.assertEqual(self.state(),"unknown")

    def test_response_identity_role_mismatch(self):
        for response in (self.response(AIR),self.response(role="mobility")):
            with self.assertRaises(ValueError): self.h.accept_probe(PRO,self.h.begin_probe(PRO),response,authenticated_peer_id=PRO)
            self.assertEqual(self.state(),"unknown")

    def test_expired_replaced_and_replayed_probe(self):
        first = self.h.begin_probe(PRO)
        token = self.h.begin_probe(PRO)
        with self.assertRaises(ValueError): self.h.accept_probe(PRO,first,self.response(),authenticated_peer_id=PRO)
        self.t += 16
        with self.assertRaises(ValueError): self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=PRO)
        token = self.h.begin_probe(PRO)
        self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=PRO)
        with self.assertRaises(ValueError): self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=PRO)

    def test_concurrent_probe_consumption(self):
        token = self.h.begin_probe(PRO)
        def attempt(_):
            try: self.h.accept_probe(PRO,token,self.response(),authenticated_peer_id=PRO); return True
            except ValueError: return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(16))),1)

    def test_reported_permissions_ignored(self):
        self.probe(permitted_operations=["backup"]); self.h.set_busy(PRO,False)
        req = router.Request("backup","Dvir-Core",frozenset({"git"}))
        self.assertEqual(self.h.route(req,router)["status"],"blocked")

    def test_busy_and_preference(self):
        self.probe(); self.probe(AIR,"mobility")
        self.h.set_busy(PRO,False); self.h.set_busy(AIR,False)
        self.assertEqual(self.h.route(self.request,router)["target_id"],AIR)
        self.h.set_busy(AIR,True)
        self.assertEqual(self.h.route(self.request,router)["target_id"],PRO)

    def test_device_clock_ignored_and_load_not_busy(self):
        self.probe(observed_at=-99999,load_per_cpu=3.5)
        self.assertEqual(self.state(),"busy_unknown")
        row = next(x for x in self.h.status() if x["node_id"]==PRO)
        self.assertEqual(row["age_seconds"],0)
        self.assertEqual(row["load_per_cpu"],3.5)
        self.assertFalse(row["sleep_verified"])

    def test_invalid_payload_invalidates_old_observation(self):
        self.probe(); self.h.set_busy(PRO,False)
        with self.assertRaises(ValueError): self.probe(load_per_cpu=float("nan"))
        self.assertEqual(self.state(),"unknown")

if __name__ == "__main__": unittest.main()
