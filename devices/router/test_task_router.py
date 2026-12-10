import unittest
from dataclasses import replace
from task_router import Request, Snapshot, route

PRO = "00000000-0000-4000-8000-000000000001"
AIR = "00000000-0000-4000-8000-000000000002"
DR = "00000000-0000-4000-8000-000000000003"
OTHER = "00000000-0000-4000-8000-000000000004"
NOW = 1000


def node(node_id, role, **kw):
    result = Snapshot(node_id, role, NOW, True, True, frozenset({"git", "python", "mlx"}),
                      frozenset({"Dvir-Core"}), frozenset({"development", "model-inference", "backup", "diagnostics"}))
    return replace(result, **kw)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.pro = node(PRO, "home-server")
        self.air = node(AIR, "mobility")
        self.req = Request("development", "Dvir-Core", frozenset({"git"}))

    def call(self, rows, req=None):
        return route(req or self.req, rows, now=NOW)

    def test_prefer_mobility_for_development(self):
        out = self.call([self.pro, self.air])
        self.assertEqual(out["target_id"], AIR)
        self.assertFalse(out["execution_authorized"])

    def test_prefer_home_server_for_inference(self):
        self.assertEqual(self.call([self.air, self.pro], replace(self.req, operation="model-inference", required_capabilities=frozenset({"mlx"})))["target_id"], PRO)

    def test_automatic_choice_uses_fresh_eligible_node(self):
        out = self.call([replace(self.air, connected=False), self.pro])
        self.assertEqual(out["target_id"], PRO)
        self.assertIn("connection_unverified", out["excluded"][AIR])

    def test_explicit_target_never_falls_back(self):
        out = self.call([replace(self.air, connected=False), self.pro], replace(self.req, target_id=AIR))
        self.assertEqual(out["status"], "blocked")
        self.assertIsNone(out["target_id"])
        self.assertEqual(self.call([self.pro], replace(self.req, target_id=OTHER))["reason"], "explicit_target_unknown")

    def test_stale_future_and_invalid_times(self):
        for t in (NOW-61, NOW+1, float("nan"), True):
            with self.subTest(t=t):
                out = self.call([replace(self.pro, observed_at=t)])
                self.assertIn("stale_observation", out["excluded"][PRO])
        self.assertEqual(self.call([replace(self.pro, observed_at=NOW-60)])["target_id"], PRO)

    def test_missing_project_capability_permission(self):
        for change, reason in (({"projects": frozenset()}, "project_unavailable_or_unknown"),
                               ({"capabilities": frozenset()}, "capabilities_missing_or_unknown"),
                               ({"permitted_operations": frozenset()}, "operation_not_authorized")):
            with self.subTest(reason=reason):
                out = self.call([replace(self.pro, **change)])
                self.assertIn(reason, out["excluded"][PRO])
                self.assertIsNone(out["target_id"])

    def test_unknown_verification_and_busy_block(self):
        out = self.call([replace(self.pro, verified=None, busy=None)])
        self.assertIn("connection_unverified", out["excluded"][PRO])
        self.assertIn("device_busy_or_unknown", out["excluded"][PRO])

    def test_dr_not_regular_executor(self):
        dr = node(DR, "disaster-recovery")
        self.assertEqual(self.call([dr])["status"], "blocked")
        self.assertEqual(self.call([self.pro, dr], replace(self.req, operation="backup"))["target_id"], DR)

    def test_ambiguity_blocks(self):
        self.assertEqual(self.call([self.pro, node(OTHER, "home-server")])["reason"], "ambiguous_target")

    def test_duplicate_id_blocks_even_when_explicit(self):
        self.assertEqual(self.call([self.pro, replace(self.air, node_id=PRO)], replace(self.req, target_id=PRO))["reason"], "duplicate_device_identity")

    def test_invalid_request(self):
        for req in (replace(self.req, project="../Music"), replace(self.req, operation="shell"), replace(self.req, required_capabilities=["git"]), replace(self.req, target_id="unknown")):
            with self.subTest(req=req), self.assertRaises(ValueError):
                self.call([self.pro], req)

    def test_no_observations_blocks(self):
        self.assertEqual(self.call([])["reason"], "no_eligible_device")


if __name__ == "__main__":
    unittest.main()
