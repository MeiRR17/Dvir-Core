import tempfile,unittest,subprocess
from pathlib import Path
from project_inventory import inventory

def git(p,*args):
    return subprocess.run(["/usr/bin/git","-C",str(p),*args],capture_output=True,text=True,check=True)
def make_repo(p):
    p.mkdir()
    git(p,"init","-q")
    git(p,"-c","user.email=fixture@example.invalid","-c","user.name=Fixture","commit","--allow-empty","-qm","private fixture message")
class TestInventory(unittest.TestCase):
    def test_stable_id_and_private_message(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"fixture";make_repo(p)
            a=inventory(root)["projects"][0];b=inventory(root)["projects"][0]
            self.assertEqual(a["id"],b["id"]);self.assertEqual(a["tracked_changes"],0)
            self.assertEqual(len(a["commits"]),1);self.assertNotIn("private fixture message",str(a))
            self.assertNotIn(t,str(a))
    def test_workstream_identity_and_no_inferred_assignment(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/"projects";root.mkdir()
            p=root/"Dvir-Core-maintenance";make_repo(p)
            git(p,"branch","-M","feature/macos-maintenance")
            other=root/"unrelated";make_repo(other)
            ws=Path(t)/"worktrees";ws.mkdir()
            git(p,"worktree","add","-b","workstream/dvir-core-a1",str(ws/"a1"))
            make_repo(ws/"a2");git(ws/"a2","branch","-M","workstream/dvir-core-a2")
            plan={"workstreams":[{"id":"A0","branch":"feature/macos-maintenance"},{"id":"A1","branch":"workstream/dvir-core-a1"},{"id":"A2","branch":"workstream/dvir-core-a2"}],
                  "tasks":[{"id":"A1-01","workstream":"A1"}]}
            d=inventory(root,seconds=15,worktree_root=ws,plan=plan)
            rows={x["name"]:x for x in d["projects"]};w={x["workstream"]:x for x in rows[p.name]["workstreams"]}
            self.assertTrue(w["A0"]["verified"]);self.assertTrue(w["A1"]["verified"])
            self.assertFalse(w["A2"]["verified"]);self.assertIsNone(w["A2"]["head"])
            self.assertEqual(w["A1"]["task_ids"],["A1-01"]);self.assertNotIn("workstreams",rows["unrelated"])
    def test_limit_is_partial(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);make_repo(root/"a");make_repo(root/"b")
            d=inventory(root,limit=1);self.assertTrue(d["partial"]);self.assertEqual(len(d["projects"]),1)
    def test_refresh_preserves_snapshot_on_missing_directory(self):
        import json
        from project_inventory import refresh
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);state=root/"snapshot.json";state.write_text('{"old":true}')
            plan=root/"plan.json";plan.write_text('{}')
            status,result=refresh(plan,root=root/"missing",state=state)
            self.assertEqual(status,409);self.assertFalse(result["ok"]);self.assertEqual(json.loads(state.read_text()),{"old":True})
    def test_refresh_synthetic_success(self):
        import json
        from project_inventory import refresh
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);repos=root/"repos";repos.mkdir();make_repo(repos/"fixture")
            state=root/"snapshot.json";plan=root/"plan.json";plan.write_text('{}')
            status,result=refresh(plan,root=repos,state=state)
            self.assertEqual(status,200);self.assertEqual(result["projects"],1)
            self.assertEqual(json.loads(state.read_text())["projects"][0]["name"],"fixture")
