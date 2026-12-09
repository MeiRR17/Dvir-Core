import tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from assignments import git,preview,reserve,read_state,release
class AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();base=Path(self.tmp.name)
        self.repo=base/"repo";self.repo.mkdir();self.wt=base/"worktrees";self.wt.mkdir();self.state=base/"state"
        git(self.repo,"init","-q");git(self.repo,"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","--allow-empty","-qm","fixture")
        git(self.repo,"branch","-M","feature/macos-maintenance")
        for owner in ("a1","a2"):git(self.repo,"worktree","add","-b","workstream/dvir-core-"+owner,str(self.wt/owner))
        self.plan={"workstreams":[{"id":"A1"},{"id":"A2"}],"tasks":[{"id":"A1-01","workstream":"A1","status":"planned","depends_on":[]},{"id":"A1-02","workstream":"A1","status":"planned","depends_on":["A1-01"]},{"id":"A2-01","workstream":"A2","status":"planned","depends_on":[]}]}
        self.head=git(self.repo,"rev-parse","HEAD")
    def tearDown(self):self.tmp.cleanup()
    def reserve(self,task,owner,head=None):
        return reserve(self.plan,self.repo,self.wt,self.state,task,owner,head or self.head)
    def test_two_isolated_reservations(self):
        a=self.reserve("A1-01","A1");b=self.reserve("A2-01","A2")
        self.assertNotEqual(a["branch"],b["branch"]);self.assertFalse(a["agent_launched"]);self.assertFalse(b["execution_authorized"])
        self.assertEqual(len(read_state(self.state)),2)
        self.assertEqual(git(self.wt/"a1","rev-parse","HEAD"),self.head)
        self.assertEqual(git(self.wt/"a2","rev-parse","HEAD"),self.head)
    def test_conflicts_and_dependencies(self):
        self.reserve("A1-01","A1")
        for task,owner in [("A1-01","A1"),("A2-01","A1"),("A1-02","A1")]:
            with self.assertRaises(ValueError):self.reserve(task,owner)
        self.assertEqual(len(read_state(self.state)),1)
    def test_stale_head_and_branch(self):
        with self.assertRaises(ValueError):self.reserve("A1-01","A1","0"*40)
        git(self.wt/"a1","checkout","--detach",self.head)
        with self.assertRaises(ValueError):self.reserve("A1-01","A1")
        self.assertEqual(read_state(self.state),{})
    def test_preview_read_only(self):
        d=preview(self.plan,self.repo,self.wt,self.state)
        self.assertEqual(d["reservations"],0);self.assertFalse(self.state.exists())
        self.assertEqual(d["workstreams"][0]["dependency_ready"],["A1-01"])

    def test_release_requires_reservation_identity(self):
        self.reserve("A1-01","A1")
        with self.assertRaises(ValueError):release(self.state,"A1-01","A2",self.head)
        with self.assertRaises(ValueError):release(self.state,"A1-01","A1","0"*40)
        self.assertTrue(release(self.state,"A1-01","A1",self.head)["released"])
        self.assertEqual(read_state(self.state),{})
        self.reserve("A1-01","A1")
