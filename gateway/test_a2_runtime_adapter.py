import os
import tempfile
import subprocess
import time
import unittest
import uuid
from pathlib import Path
from a2_runtime_adapter import RuntimeAdapter,ready_nodes

class Fixture:
    def __init__(self):
        self.allowed=True; self.records={}; self.calls=[];self.fail=False
    def model(self,p):return "fixture-"+p
    def capabilities(self):return {"fixture":True}
    def admission(self,p):return self.allowed
    def submit(self,p,prompt,reason,scope,effort,previous):
        self.calls.append(previous)
        if self.fail:raise TimeoutError("uncertain fixture")
        task=str(uuid.uuid4())
        native=self.records[previous]["session_id"] if previous else str(uuid.uuid4())
        self.records[task]={"task_id":task,"provider":p,"scope":scope,"requested_model":self.model(p),
                            "session_id":native,"observed_models":[self.model(p)],"status":"running"}
        return {"task_id":task,"provider":p}
    def status(self,t):return self.records[t]
    def cancel(self,t):self.records[t]["cancellation_requested"]=True;return {"status":"cancellation_requested"}
    def output(self,t,offset):return {"output":"fixture result"[offset:]}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/"ledger"; self.backend=Fixture()
        self.a=RuntimeAdapter(self.root,self.backend)
        self.s=self.a.create_session("codex")
    def tearDown(self):self.tmp.cleanup()
    def start(self):return self.a.start_turn(self.s,"fixture","test","one")
    def complete(self,t):
        self.backend.records[t["task"]]["status"]="completed"
        return self.a.status(self.s)["turn"]
    def test_same_session_resume_and_restart(self):
        t=self.complete(self.start())
        self.a=RuntimeAdapter(self.root,self.backend)
        u=self.complete(self.a.resume(self.s,"followup","test","two"))
        self.assertEqual(t["native_session"],u["native_session"])
        self.assertEqual(self.backend.calls,[None,t["task"]])
        self.assertEqual(self.a.output(self.s)["output"],"fixture result")
    def test_idempotency(self):
        self.assertEqual(self.start()["id"],self.start()["id"])
        self.assertEqual(len(self.backend.calls),1)
        with self.assertRaises(ValueError):self.a.start_turn(self.s,"changed","test","one")
    def test_billing_gate(self):
        self.backend.allowed=False
        with self.assertRaises(PermissionError):self.start()
        self.assertFalse(self.backend.calls)
    def test_unknown_outcome_no_retry(self):
        self.backend.fail=True
        with self.assertRaises(TimeoutError):self.start()
        self.a=RuntimeAdapter(self.root,self.backend)
        self.assertEqual(self.a.status(self.s)["turn"]["status"],"outcome_unknown")
        self.assertEqual(self.start()["status"],"outcome_unknown")
        with self.assertRaises(ValueError):self.a.start_turn(self.s,"new","test","two")
        self.assertEqual(len(self.backend.calls),1)
    def test_cancel_not_confirmed(self):
        t=self.start()
        self.a.cancel(self.s)
        self.assertEqual(self.a.status(self.s)["turn"]["status"],"cancel_requested")
        self.backend.records[t["task"]]["status"]="cancelled"
        self.assertEqual(self.a.status(self.s)["turn"]["status"],"cancelled")
    def test_events_replay(self):
        t=self.start();e=self.a.events(self.s)
        self.complete(t)
        f=self.a.events(self.s,e["next_cursor"])
        self.assertEqual([x["state"] for x in f["events"]],["completed"])
        self.assertEqual(self.a.events(self.s,f["next_cursor"])["events"],[])
    def test_model_mismatch(self):
        t=self.start();self.backend.records[t["task"]]["observed_models"]=["wrong"]
        self.assertEqual(self.complete(t)["status"],"outcome_unknown")
    def test_changed_session(self):
        self.complete(self.start());u=self.a.resume(self.s,"followup","test","two")
        self.backend.records[u["task"]]["session_id"]=str(uuid.uuid4())
        self.assertEqual(self.complete(u)["status"],"outcome_unknown")
    def test_unknown_session(self):
        with self.assertRaises(ValueError):self.a.status(str(uuid.uuid4()))
    def test_closed(self):
        self.a.close(self.s)
        with self.assertRaises(ValueError):self.start()
    def test_dag(self):
        g={"A0":[],"A1":["A0"],"A2":["A0"],"A3":["A1","A2"]}
        self.assertEqual(ready_nodes(g,[]),["A0"])
        self.assertEqual(ready_nodes(g,["A0"]),["A1","A2"])
        self.assertEqual(ready_nodes(g,["A0","A1"]),["A2"])
        for bad in ({"x":["y"]},{"x":["y"],"y":["x"]}):
            with self.assertRaises(ValueError):ready_nodes(bad,[])
        with self.assertRaises(ValueError):ready_nodes(g,["A3"])
    def test_stale_dispatching_no_automatic_retry(self):
        with self.a.tx() as db:
            tid=str(uuid.uuid4())
            db.execute("INSERT INTO turns(id,session,idem,digest,status) VALUES(?,?,?,?,?)",
                       (tid,self.s,"uncertain","fixture","dispatching"))
            db.execute("INSERT INTO events(session,turn,state,at) VALUES(?,?,?,?)",
                       (self.s,tid,"dispatching",time.time()-120))
        self.assertEqual(self.a.status(self.s)["turn"]["status"],"outcome_unknown")
        with self.assertRaises(ValueError):self.start()
        self.assertFalse(self.backend.calls)
    def test_two_real_git_worktrees(self):
        base=Path(self.tmp.name)/"source";base.mkdir()
        env={"PATH":"/usr/bin:/bin","HOME":self.tmp.name,"GIT_CONFIG_NOSYSTEM":"1",
             "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
        def git(root,*args):
            return subprocess.run(["/usr/bin/git","-c","core.hooksPath=/dev/null",
                "-c","init.templateDir=","-C",str(root),*args],env=env,
                capture_output=True,text=True,check=True,timeout=15).stdout.strip()
        git(base,"init","-q");(base/"fixture.txt").write_text("base")
        git(base,"add","fixture.txt")
        git(base,"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","base")
        sha=git(base,"rev-parse","HEAD")
        graph={"A0":[],"A1":["A0"],"A2":["A0"],"A3":["A1","A2"]}
        roots=[]
        for role in ready_nodes(graph,["A0"]):
            work=base.parent/role;git(base,"worktree","add","-qb","fixture/"+role,str(work),sha)
            (work/"fixture.txt").write_text(role);roots.append(work)
        self.assertEqual([x.name for x in roots],["A1","A2"])
        self.assertEqual((base/"fixture.txt").read_text(),"base")
        self.assertNotEqual((roots[0]/"fixture.txt").read_text(),(roots[1]/"fixture.txt").read_text())
        self.assertEqual(git(base,"status","--porcelain"),"")
        self.assertEqual(ready_nodes(graph,["A0","A1","A2"]),["A3"])
    def test_private_root(self):
        p=Path(self.tmp.name)/"bad";p.mkdir(mode=0o755);p.chmod(0o755)
        with self.assertRaises(PermissionError):RuntimeAdapter(p,self.backend)

if __name__=="__main__":unittest.main()
