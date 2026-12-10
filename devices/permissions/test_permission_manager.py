import concurrent.futures
import pathlib
import tempfile
import unittest
import uuid
from dataclasses import replace
from permission_manager import Ledger, Scope


class PermissionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = Ledger(self.tmp.name)
        self.scope = Scope(str(uuid.uuid4()), "Dvir-Core", "development", "project.test", "a"*64)

    def issue(self, **kw):
        return self.ledger.issue(self.scope, now=100, ttl=60, owner_approval="fixture consent", **kw)

    def test_exact_once(self):
        g = self.issue()
        out = self.ledger.authorize_once(g, self.scope, now=101)
        self.assertTrue(out["authorized"])
        self.assertFalse(out["execution_dispatched"])
        self.assertFalse(self.ledger.authorize_once(g, self.scope, now=102)["authorized"])

    def test_mismatched_scope_does_not_consume(self):
        g = self.issue()
        for scope in (replace(self.scope, node_id=str(uuid.uuid4())), replace(self.scope, project="Music"), replace(self.scope, action="project.edit"), replace(self.scope, plan_hash="b"*64), replace(self.scope, operation="backup", action="backup.create")):
            self.assertFalse(self.ledger.authorize_once(g, scope, now=101)["authorized"])
        self.assertTrue(self.ledger.authorize_once(g, self.scope, now=101)["authorized"])

    def test_expired_or_future(self):
        g = self.issue()
        for t in (99, 160, 161):
            self.assertFalse(self.ledger.authorize_once(g, self.scope, now=t)["authorized"])

    def test_revocation(self):
        g = self.issue()
        self.assertTrue(self.ledger.revoke(g))
        self.assertFalse(self.ledger.revoke(g))
        self.assertFalse(self.ledger.authorize_once(g, self.scope, now=101)["authorized"])

    def test_concurrent_consumption(self):
        g = self.issue()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.ledger.authorize_once(g, self.scope, now=101)["authorized"], range(16)))
        self.assertEqual(sum(results), 1)

    def test_invalid_scope(self):
        for s in (replace(self.scope, project="../Music"), replace(self.scope, action="shell"), replace(self.scope, plan_hash="bad"), replace(self.scope, node_id="unknown")):
            with self.assertRaises(ValueError): self.ledger.issue(s, now=100, ttl=60, owner_approval="fixture")

    def test_invalid_approval_or_ttl(self):
        for ttl, approval in ((0,"yes"),(3601,"yes"),(True,"yes"),(60,"")):
            with self.assertRaises(ValueError): self.ledger.issue(self.scope, now=100, ttl=ttl, owner_approval=approval)

    def test_unknown_grant(self):
        self.assertFalse(self.ledger.authorize_once(str(uuid.uuid4()), self.scope, now=101)["authorized"])

    def test_persistence(self):
        g = self.issue()
        other = Ledger(self.tmp.name)
        self.assertTrue(other.authorize_once(g, self.scope, now=101)["authorized"])
        self.assertFalse(self.ledger.authorize_once(g, self.scope, now=102)["authorized"])

    def test_private_directory(self):
        path = pathlib.Path(self.tmp.name)/"public"
        path.mkdir(mode=0o755)
        with self.assertRaises(ValueError): Ledger(path)


if __name__ == "__main__": unittest.main()
