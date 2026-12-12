import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import plans
import runtime
import step_workspace as w

class WorkspaceTests(unittest.TestCase):
    def test_real_isolated_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            with patch.object(runtime,"ROOT",base/"state"):
                runtime.setup()
                source=base/"source";source.mkdir()
                w.git(source,"init","--quiet")
                (source/"file.txt").write_text("original")
                w.git(source,"add","file.txt")
                w.git(source,"-c","user.name=Test","-c","user.email=test@example.invalid","commit","-qm","base")
                sha=w.git(source,"rev-parse","HEAD")
                plan=plans.plan_create({"goal":"fixture","steps":[{"id":"s","action":"edit","dependencies":[],"acceptance_tests":["check"],"expected_files":["file.txt"],"rollback":"discard"}]},"planner","fixture")
                pid=plan["plan_id"]
                plans.plan_review(pid,"reviewer","accepted","fixture")
                plans.plan_approve(pid,plan["plan_hash"],"fixture")
                assignment=plans.assign_step(pid,"s","codex",None,plan["plan_hash"])["assignment"]
                args=(pid,"s","codex",sha,assignment["revision"])
                with patch.object(w.projects,"audit_root",return_value=source):
                    with self.assertRaises(PermissionError):w.prepare(*args)
                    with self.assertRaises(ValueError):w.prepare(pid,"s","codex","0"*40,assignment["revision"],owner_approved=True)
                    w.prepare(*args,owner_approved=True)
                    checkout=runtime.ROOT/"step-workspaces"/pid/"s"/"checkout"
                    self.assertEqual(w.git(checkout,"rev-parse","HEAD"),sha)
                    (checkout/"file.txt").write_text("changed")
                    self.assertEqual((source/"file.txt").read_text(),"original")
                    self.assertEqual(w.observation(runtime.ROOT,plans.plan_get(pid),"s")["state"],"prepared")
                    with self.assertRaises(ValueError):w.prepare(*args,owner_approved=True)
                    plans.assign_step(pid,"s","claude",assignment["revision"],plan["plan_hash"])
                    self.assertEqual(w.observation(runtime.ROOT,plans.plan_get(pid),"s")["state"],"assignment_changed")
                    self.assertEqual(plans.plan_get(pid)["steps"]["s"]["status"],"pending")

if __name__=="__main__":unittest.main()
