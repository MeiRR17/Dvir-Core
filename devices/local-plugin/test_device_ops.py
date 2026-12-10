import pathlib
import subprocess
import tempfile
import unittest
import uuid
from unittest.mock import patch
import device_ops as d


class DeviceOpsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name).resolve()
        self.id = str(uuid.uuid4())
        self.identity = {"node_id": self.id}
        self.repo = self.base / "Demo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "example.txt").write_text("initial")
        subprocess.run(["git", "-C", str(self.repo), "add", "example.txt"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"], check=True)

    def test_identity(self):
        self.assertEqual(d.assert_target(self.identity, self.id), self.id)
        with self.assertRaises(ValueError): d.assert_target(None, self.id)
        with self.assertRaises(ValueError): d.assert_target(self.identity, str(uuid.uuid4()))

    def test_wrong_target_no_git(self):
        with patch.object(d, "git_probe") as probe:
            with self.assertRaises(ValueError): d.diagnose(self.identity, str(uuid.uuid4()), self.base, "Demo")
            probe.assert_not_called()

    def test_traversal(self):
        for name in ("..", "../Demo", "/Demo", "a/b", "a\\b", "C:Demo"):
            with self.subTest(name=name), self.assertRaises(ValueError): d.checkout_root(self.base, name)

    def test_symlink(self):
        (self.base / "Link").symlink_to(self.repo, target_is_directory=True)
        with self.assertRaises(ValueError): d.checkout_root(self.base, "Link")

    def test_real_git_probe(self):
        out = d.diagnose(self.identity, self.id, self.base, "Demo")
        self.assertFalse(out["tracked_changes_present"])
        self.assertEqual(len(out["head"]), 40)
        (self.repo / "example.txt").write_text("changed")
        out = d.diagnose(self.identity, self.id, self.base, "Demo")
        self.assertTrue(out["tracked_changes_present"])
        self.assertNotIn("changed", str(out).replace("changes", ""))

    def test_git_environment_override_ignored(self):
        with patch.dict("os.environ", {"GIT_DIR": "/nonexistent", "GIT_WORK_TREE": "/nonexistent"}):
            self.assertFalse(d.diagnose(self.identity, self.id, self.base, "Demo")["tracked_changes_present"])


if __name__ == "__main__": unittest.main()
