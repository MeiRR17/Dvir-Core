import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import delegated_work as d
import runtime,projects
class DelegationTests(unittest.TestCase):
    def test_lifecycle_and_paths(self):
        with tempfile.TemporaryDirectory() as t,patch.object(runtime,"ROOT",Path(t)/"state"),patch.object(projects,"BASE",Path(t)/"projects"):
            projects.BASE.mkdir()
            root=projects.BASE/"example";root.mkdir();(root/".git").mkdir()
            (root/"ROADMAP.md").write_text("fixture")
            (root/"CLAUDE.md").symlink_to(Path(t)/"outside")
            a=d.dispatch("example","claude","implement fixture",["test"])
            self.assertEqual(a["roadmap_paths"],["ROADMAP.md"])
            self.assertEqual(d.inbox("codex")["tasks"],[])
            self.assertNotIn("goal",d.inbox("claude")["tasks"][0])
            self.assertEqual(d.task(a["id"])["goal"],"implement fixture")
            b=d.transition(a["id"],a["revision"],"received")
            with self.assertRaises(ValueError):d.transition(a["id"],a["revision"],"received")
            c=d.transition(a["id"],b["revision"],"reported","synthetic report")
            self.assertFalse(c["execution_verified"])
            with self.assertRaises(ValueError):d.transition(a["id"],c["revision"],"reported","again")
            with self.assertRaises(ValueError):d.dispatch("../outside","claude","x",["x"])
    def test_symlink_project_denied(self):
        with tempfile.TemporaryDirectory() as t,patch.object(projects,"BASE",Path(t)/"projects"):
            projects.BASE.mkdir()
            target=Path(t)/"outside";target.mkdir();(target/".git").mkdir()
            (projects.BASE/"link").symlink_to(target)
            with self.assertRaises(ValueError):d.project_root("link")
if __name__=="__main__":unittest.main()
