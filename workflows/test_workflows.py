"""Unit and real Dagu 2.27.0 qualification on disposable local state only."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from workflows.api import WorkflowAPI
from workflows.contract import digest,validate
from workflows.ledger import Ledger
from workflows.library import fixture,library
from workflows.graph import graph
from workflows.runtime import Dispatcher,execute_step,compile_dag,BLOCKED,drain

DAGU=os.environ.get("DVIR_TEST_DAGU","/opt/homebrew/bin/dagu")
REAL=Path(DAGU).is_file()

class ContractTests(unittest.TestCase):
    def test_library(self):
        self.assertEqual(list(library()),["P%02d"%i for i in range(1,15)])
        for d in library().values():
            self.assertEqual(len(validate(d)),len(d["nodes"]))
            self.assertEqual(d["version"],"1.0.0")
    def test_react_flow_projection(self):
        d=fixture()
        g=graph(d)
        self.assertEqual(g["definition_digest"],digest(d))
        self.assertEqual(len(g["nodes"]),6)
        self.assertEqual(len(g["edges"]),5)
        self.assertEqual(g["edges"][0]["source"],"plan")
        self.assertFalse(graph(library()["P01"])["executable"])
    def test_missing_dep(self):
        d=fixture()
        d["nodes"][1]["depends_on"]=["missing"]
        with self.assertRaisesRegex(ValueError,"unknown dependency"): validate(d)
    def test_cycle(self):
        d=fixture()
        d["nodes"][0]["depends_on"]=["deliver"]
        with self.assertRaisesRegex(ValueError,"cyclic"): validate(d)
    def test_disconnected_output(self):
        d=fixture()
        d["nodes"][-1]["depends_on"]=["plan"]
        with self.assertRaisesRegex(ValueError,"every node"): validate(d)
    def test_duplicate(self):
        d=fixture()
        d["nodes"][1]["id"]="plan"
        with self.assertRaisesRegex(ValueError,"duplicate"): validate(d)
    def test_limit_and_injection(self):
        for field,value in [("max_parallel",2),("max_fix_rounds",3),("incremental_budget_usd",1)]:
            d=fixture();d["limits"][field]=value
            with self.assertRaises(ValueError):validate(d)
        d=fixture();d["nodes"][0]["command"]="echo arbitrary"
        with self.assertRaises(ValueError):validate(d)
    def test_unqualified_templates(self):
        with self.assertRaises(PermissionError):
            compile_dag(library()["P01"],"/tmp",str(uuid.uuid4()),uuid.uuid4().hex)

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="dvir-a8-test-")
        self.l=Ledger(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def submit(self,key="same",goal="Synthetic report"):
        return self.l.submit("fixture-owner","fixture",key,goal,fixture())
    def test_persist_and_idempotency(self):
        r=self.submit()
        reopened=Ledger(self.tmp.name)
        self.assertEqual(reopened.submit("fixture-owner","fixture","same","Synthetic report",fixture()),r)
        self.assertEqual(reopened.state(r)["state"],"queued")
        with self.assertRaisesRegex(ValueError,"conflict"):self.submit(goal="Other")
        with self.assertRaises(PermissionError):reopened.state(r,"other","fixture")
    def test_concurrent_dedup(self):
        with ThreadPoolExecutor(max_workers=5) as ex:
            ids=list(ex.map(lambda _:self.submit(),range(10)))
        self.assertEqual(len(set(ids)),1)
    def test_pause_resume_cancel_queued(self):
        r=self.submit()
        self.assertEqual(self.l.control(r,"pause"),"paused")
        self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
        self.assertEqual(self.l.control(r,"resume"),"queued")
        self.assertEqual(self.l.control(r,"cancel"),"canceled")
        self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
    def test_deadline_queued(self):
        r=self.submit()
        with self.l.tx() as db:db.execute("UPDATE runs SET deadline=? WHERE id=?",(time.time()-1,r))
        self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
        self.assertEqual(self.l.state(r)["state"],"failed")
    def test_guard_no_false_dependency_completion(self):
        r=self.submit();token=uuid.uuid4().hex
        with self.l.tx() as db:db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,r))
        self.assertEqual(execute_step(self.l,r,token,"execute"),BLOCKED)
        self.assertEqual(execute_step(self.l,r,"0"*32,"plan"),BLOCKED)
        self.assertEqual(self.l.state(r)["nodes"][1]["attempts"],0)
    def test_unknown_reconciliation_and_fence(self):
        r=self.submit();token=uuid.uuid4().hex
        with self.l.tx() as db:
            db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,r))
            db.execute("UPDATE nodes SET state='running',attempts=1 WHERE run_id=? AND id='execute'",(r,))
        with self.l.tx() as db:self.l.reconcile(db)
        s=self.l.state(r)
        self.assertEqual(s["state"],"outcome_unknown")
        self.assertEqual(s["nodes"][1]["state"],"outcome_unknown")
        self.assertEqual(execute_step(self.l,r,token,"execute"),BLOCKED)
        self.assertIn("outcome_unknown",[e["kind"] for e in s["events"]])
        self.assertNotIn("reconciled",[e["kind"] for e in s["events"]])
    def test_unknown_attempt_exhausted(self):
        r=self.submit()
        with self.l.tx() as db:
            db.execute("UPDATE runs SET state='outcome_unknown' WHERE id=?",(r,))
            db.execute("UPDATE nodes SET state='outcome_unknown',attempts=1 WHERE run_id=? AND id='plan'",(r,))
        with self.l.tx() as db:self.l.reconcile(db)
        self.assertEqual(self.l.state(r)["state"],"outcome_unknown")
    def test_api_default_deny_and_scope(self):
        req={"workflow_id":"P01-fixture","definition_digest":digest(fixture()),
             "idempotency_key":"api","inputs":{"goal":"Synthetic"}}
        with self.assertRaises(PermissionError):
            WorkflowAPI(self.l,lambda *args:False).submit("fixture-owner","fixture",req)
        api=WorkflowAPI(self.l,lambda p,j,o,t:p=="fixture-owner" and j=="fixture")
        with self.assertRaises(PermissionError):
            api.submit("fixture-owner","fixture",req)
        r=self.submit("api","Synthetic") # inert record; no dispatch authority
        self.assertEqual(api.status("fixture-owner","fixture",r)["state"],"queued")
        self.assertEqual(api.events("fixture-owner","fixture",r,0,1)["items"][0]["seq"],1)
        with self.assertRaises(PermissionError):api.status("other","fixture",r)
        bad=dict(req,definition_digest="0"*64)
        with self.assertRaises(PermissionError):api.submit("fixture-owner","fixture",bad)
        self.assertEqual(api.cancel("fixture-owner","fixture",r)["state"],"canceled")
    def test_one_dispatcher(self):
        lock=self.l.root/"dispatcher.lock"
        fd=os.open(lock,os.O_CREAT|os.O_WRONLY,0o600)
        with os.fdopen(fd,"a") as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            r=self.submit()
            self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
            self.assertEqual(self.l.state(r)["state"],"queued")
    def test_false_engine_success_is_not_completion(self):
        r=self.submit()
        from unittest.mock import patch
        with patch("workflows.runtime.subprocess.Popen") as launch:
            self.assertIsNone(Dispatcher(self.l,"/usr/bin/true").run_next())
            launch.assert_not_called()
        s=self.l.state(r)
        self.assertEqual(s["state"],"failed")
        self.assertIsNone(s["nodes"][-1]["output"])

@unittest.skipUnless(REAL,"Dagu binary not available")
class RealDaguTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="dvir-a8-real-")
        self.l=Ledger(self.tmp.name)
        import secrets
        self.token=secrets.token_hex(32)
        self.r=self.approved("key","Synthetic report")
        self.children=[]
    def approved(self,key,goal):
        from integrations.mcp.pilot_backend import provision_fixture_grant,PilotBackend
        d=fixture()
        req={"workflow_id":d["id"],"workflow_version":d["version"],"definition_digest":digest(d),
             "input_digest":digest({"goal":goal}),"idempotency_key":key,"inputs":{"goal":goal}}
        with self.l.connection() as db:
            exists=db.execute("SELECT 1 FROM mcp_pilot_grants WHERE request_key=?",(key,)).fetchone() if db.execute("SELECT 1 FROM sqlite_master WHERE name='mcp_pilot_grants'").fetchone() else None
        if not exists:provision_fixture_grant(self.tmp.name,self.token,req,time.time()+300)
        return PilotBackend(self.tmp.name,self.token).submit("fixture-owner","fixture",req)["run_id"]
    def tearDown(self):
        for p in self.children:
            if p.poll() is None:p.terminate();p.wait(timeout=10)
        self.tmp.cleanup()
    def launch(self):
        p=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",self.tmp.name,"--dagu",DAGU],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.children.append(p);return p
    def await_retry(self,p):
        end=time.monotonic()+12
        while time.monotonic()<end:
            s=self.l.state(self.r)
            if s["nodes"][1]["state"]=="retry_pending":return s
            if p.poll() is not None:break
            time.sleep(.02)
        self.fail("did not observe real transient retry")
    def assert_success(self):
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"succeeded",s["reason"])
        self.assertTrue(all(n["state"]=="succeeded" for n in s["nodes"]))
        self.assertEqual(s["nodes"][1]["attempts"],2)
        self.assertEqual(s["nodes"][-1]["output"]["artifact"]["fix_rounds"],1)
        self.assertEqual(s["nodes"][-1]["output"]["sha256"],digest(s["nodes"][-1]["output"]["artifact"]))
        self.assertEqual([e["seq"] for e in s["events"]],list(range(1,s["last_event_sequence"]+1)))
        self.assertEqual(sum(e["kind"]=="node_succeeded" and e["payload"]["node_id"]=="deliver" for e in s["events"]),1)
        return s
    def test_real_retry_review_fix_checkpoint_and_replay(self):
        self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
        s=self.assert_success()
        self.assertEqual(self.approved("key","Synthetic report"),self.r)
        self.assertIsNone(Dispatcher(Ledger(self.tmp.name),DAGU).run_next())
        self.assertEqual(self.l.state(self.r)["last_event_sequence"],s["last_event_sequence"])
        api=WorkflowAPI(self.l,lambda *args:True)
        self.assertEqual(len(api.artifacts("fixture-owner","fixture",self.r)["items"]),6)
        first=api.events("fixture-owner","fixture",self.r,0,2)
        second=api.events("fixture-owner","fixture",self.r,first["next_cursor"],2)
        self.assertEqual([e["seq"] for e in first["items"]+second["items"]],[1,2,3,4])
    def test_real_fifo_bounded_drain(self):
        second=self.approved("key2","Second synthetic report")
        self.assertEqual(drain(Dispatcher(self.l,DAGU),2),[self.r,second])
        self.assert_success()
        self.assertEqual(self.l.state(second)["state"],"succeeded")
        self.assertEqual(drain(Dispatcher(self.l,DAGU),1),[])
    def test_real_pause_resume(self):
        p=self.launch();self.await_retry(p)
        with self.assertRaises(PermissionError):
            self.l.control(self.r,"pause")
        self.assertEqual(p.wait(timeout=20),0)
        self.assert_success()
        self.assertEqual(self.l.state(self.r)["nodes"][0]["attempts"],1)
    def test_real_cancel(self):
        p=self.launch();self.await_retry(p)
        self.assertEqual(self.l.control(self.r,"cancel"),"cancel_requested")
        self.assertEqual(p.wait(timeout=20),0)
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"canceled")
        self.assertIsNone(s["nodes"][-1]["output"])
        self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
    def test_real_dispatcher_crash_restart(self):
        p=self.launch();self.await_retry(p)
        p.kill();p.wait(timeout=5)
        # Re-open durable state as a fresh dispatcher, not an in-memory simulation.
        self.assertIsNone(Dispatcher(Ledger(self.tmp.name),DAGU).run_next())
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"outcome_unknown")
        self.assertEqual(s["integration"]["release_state"],"reserved")
        self.assertEqual(s["nodes"][0]["attempts"],1)
        time.sleep(2.2)
        self.assertEqual(self.l.state(self.r)["last_event_sequence"],s["last_event_sequence"])
    def test_real_deadline(self):
        p=self.launch();self.await_retry(p)
        with self.l.tx() as db:
            db.execute("UPDATE runs SET deadline=? WHERE id=?",(time.time()-1,self.r))
        self.assertEqual(p.wait(timeout=20),0)
        s=self.l.state(self.r)
        self.assertIn(s["state"],("failed","outcome_unknown"))
        self.assertIsNone(s["nodes"][-1]["output"])

if __name__=="__main__":unittest.main(verbosity=2)
