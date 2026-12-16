"""Independent C002 gates on integrated source; disposable data only.

Failures are intentionally release-blocking assertions, not expectedFailure.
No remote endpoints, real provider calls, credentials or device operations.
"""
import copy
import importlib.util
import inspect
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for name in ("workspaces", "dashboard", "gateway", "planning", "integrations/mcp"):
    sys.path.append(str(ROOT / name))
sys.path.insert(0, str(ROOT))
from worker_adapter import WorkerJournal
from runtime_bridge import RuntimeBridge
from workflows.api import WorkflowAPI
from workflows.contract import digest
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.runtime import Dispatcher, execute_step, BLOCKED
import resource_intelligence as ri
import release
from a2_runtime_adapter import ExistingGateway
from test_resource_intelligence import fixture as resource_fixture, NOW

def uid():
    return str(uuid.uuid4())

def req(key="one", goal="Synthetic fixture"):
    return {"workflow_id":"P01-fixture","definition_digest":digest(fixture()),
            "idempotency_key":key,"inputs":{"goal":goal}}

class IntegratedControls(unittest.TestCase):
    def test_bridge_ledger_scope_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            l=Ledger(root)
            auth=lambda p,j,o,t:p=="fixture-owner" and j=="fixture"
            b=RuntimeBridge(WorkflowAPI(l,auth),auth)
            r=b.submit("fixture-owner","fixture",req())["run_id"]
            self.assertEqual(b.submit("fixture-owner","fixture",req())["run_id"],r)
            for p,j in (("different","fixture"),("fixture-owner","different")):
                for f in (b.status,b.events,b.artifacts,b.cancel):
                    with self.assertRaises(PermissionError): f(p,j,r)
            with self.assertRaises(ValueError):
                b.submit("fixture-owner","fixture",req(goal="Changed"))
            with self.assertRaises(PermissionError):
                b.submit("fixture-owner","fixture",dict(req(),definition_digest="0"*64))
            self.assertEqual(b.cancel("fixture-owner","fixture",r)["state"],"canceled")
            self.assertEqual(Ledger(root).state(r)["state"],"canceled")

    def test_worker_wrong_scope_stale_fence_and_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"worker.db"
            dev,project,run=uid(),uid(),uid()
            auth=lambda d,p,o:d==dev and p in (None,project)
            db=sqlite3.connect(path)
            try:
                w=WorkerJournal(db,dev,auth)
                ticket=dict(run_id=run,project_id=project,request_id=uid(),generation=1,
                            deadline=200,lease_until=150,action="fixture.sha256.v1",
                            args={"seed":"fixture-a9","rounds":3},now=100)
                with self.assertRaises(PermissionError): w.accept(**dict(ticket,project_id=uid()))
                self.assertTrue(w.accept(**ticket))
                self.assertFalse(w.accept(**ticket))
                with self.assertRaises(ValueError): w.advance(run,2,now=101)
                self.assertEqual(w.advance(run,1,now=101,batch=1),"running")
            finally: db.close()
            db=sqlite3.connect(path)
            try:
                w=WorkerJournal(db,dev,auth)
                self.assertEqual(w.advance(run,1,now=102),"succeeded")
                s=w.status(run,1)
                self.assertEqual(s["done"],3)
                self.assertEqual([x["seq"] for x in s["events"]],list(range(1,len(s["events"])+1)))
                self.assertEqual(w.advance(run,1,now=103),"succeeded")
            finally: db.close()

    def test_resource_unknown_billing_quota_and_reservation(self):
        for field,value in (("extra_billing_disabled",None),("billing_observed_at",NOW-301),("auth_mode","apiKey")):
            t,r,u=resource_fixture()
            r["providers"][0][field]=value
            self.assertEqual(ri.route(t,r,u,NOW)["status"],"blocked")
        t,r,u=resource_fixture()
        u["observations"].pop()
        self.assertEqual(ri.route(t,r,u,NOW)["status"],"blocked")
        t,r,u=resource_fixture()
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"lease.db"
            a=ri.Router(path)
            try:
                receipt=a.reserve(t,r,u,NOW)
                self.assertEqual(receipt["status"],"reserved")
                self.assertFalse(a.release(receipt["lease"],False))
            finally:a.close()
            b=ri.Router(path)
            try:self.assertEqual(b.reserve(dict(t,id="other"),r,u,NOW)["reason"],"concurrency_limit")
            finally:b.close()

    def test_workflow_fence_and_dependency_rejection(self):
        with tempfile.TemporaryDirectory() as root:
            l=Ledger(root)
            r=l.submit("fixture-owner","fixture","one","Synthetic",fixture())
            token=uuid.uuid4().hex
            with l.tx() as db:
                db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,r))
            self.assertEqual(execute_step(l,r,"0"*32,"plan"),BLOCKED)
            self.assertEqual(execute_step(l,r,token,"execute"),BLOCKED)
            self.assertEqual(l.state(r)["nodes"][1]["attempts"],0)

    def test_caught_release_failure_restores_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            (p/"server.py").write_bytes(b"prior")
            entries={"server.py":b"new","new.js":b"new"}
            before=release.previous(p,entries)
            def fail():raise RuntimeError("synthetic readiness failure")
            with self.assertRaises(RuntimeError):
                release.transaction(p,entries,fail,lambda x:None,lambda:None)
            self.assertEqual(release.previous(p,entries),before)

class MandatoryReleaseGates(unittest.TestCase):
    def test_SEC001_legacy_gateway_requires_authenticated_scope(self):
        # Static contract check only: never import the real MCP server or call a provider.
        import ast
        tree=ast.parse((ROOT/"gateway/mcp_server.py").read_text())
        bypass=[]
        for f in tree.body:
            if isinstance(f,ast.FunctionDef) and f.name in ("agent_prompt","agent_resume","agent_review","agent_status"):
                if len(f.body)==2 and isinstance(f.body[-1],ast.Return) and isinstance(f.body[-1].value,ast.Call):
                    call=f.body[-1].value.func
                    if isinstance(call,ast.Attribute) and isinstance(call.value,ast.Name) and call.value.id=="r":
                        bypass.append(f.name)
        self.assertEqual(bypass,[], "legacy handlers directly delegate without mandatory policy in wrapper; prove authenticated transport and downstream gate")

    def test_SEC001_worker_stop_after_execution_revocation(self):
        db=sqlite3.connect(":memory:")
        try:
            dev,project,run=uid(),uid(),uid()
            revoked=False
            def policy(d,p,o):
                return d==dev and p in (None,project) and not revoked
            w=WorkerJournal(db,dev,policy)
            w.accept(run_id=run,project_id=project,request_id=uid(),generation=1,
                     deadline=200,lease_until=150,action="fixture.sha256.v1",
                     args={"seed":"fixture-a9","rounds":20},now=100)
            w.advance(run,1,now=101,batch=1)
            revoked=True
            with self.assertRaises(PermissionError):w.advance(run,1,now=102)
            # Local self-stop or separate authenticated stop authority must remain available.
            # The existing API does not provide either independent authority in this scenario.
            try:w.cancel(run,1,now=103)
            except PermissionError:pass
            state=db.execute("SELECT state FROM worker_runs WHERE run_id=?",(run,)).fetchone()[0]
            self.assertIn(state,("canceled","interrupted"),"revoked active work remains busy; independent stop not available")
        finally:db.close()

    def test_SEC003_bridge_binds_exact_submission(self):
        with tempfile.TemporaryDirectory() as root:
            l=Ledger(root)
            seen=[]
            def auth(p,j,o,t):
                seen.append((o,t))
                return p=="fixture-owner" and j=="fixture"
            b=RuntimeBridge(WorkflowAPI(l,auth),auth)
            expected=req()
            b.submit("fixture-owner","fixture",expected)
            targets=[t for o,t in seen if o=="submit"]
            self.assertTrue(targets and all(t==expected or t==digest(expected) for t in targets),
                            "both authorization layers must bind canonical complete request, not workflow ID only")

    def test_SEC003_dispatch_rechecks_revocation(self):
        with tempfile.TemporaryDirectory() as root:
            l=Ledger(root)
            allowed=True
            def auth(*args):return allowed
            b=RuntimeBridge(WorkflowAPI(l,auth),auth)
            r=b.submit("fixture-owner","fixture",req())["run_id"]
            allowed=False
            # A harmless local executable is substituted for Dagu. Mock ensures no process is launched.
            with patch("workflows.runtime.subprocess.Popen",side_effect=OSError("fixture launch blocked")) as launch:
                Dispatcher(l,"/usr/bin/true").run_next()
                self.assertFalse(launch.called,"queued run reached process launch after authorization revocation")

    def test_SEC005_provider_dependency_and_admission(self):
        # Exact source tree must contain the delegated jobs backend.
        self.assertTrue((ROOT/"gateway/jobs.py").is_file(),
                        "provider dispatch dependency absent; no verified locked quota/reservation path")

    def test_REL001_abrupt_release_death_recovers_prior(self):
        with tempfile.TemporaryDirectory() as root:
            stage=Path(root)/"stage";stage.mkdir()
            (stage/"server.py").write_bytes(b"prior")
            (stage/"entry.js").write_bytes(b"prior-entry")
            script="""import os,sys
from pathlib import Path
import release
stage=Path(sys.argv[1])
original=release.write
def crash(root,rel,data):
    original(root,rel,data)
    os._exit(73)
release.write=crash
release.transaction(stage,{'server.py':b'next','entry.js':b'next-entry'},lambda:None,lambda old:None,lambda:None)
"""
            env=dict(os.environ,PYTHONPATH=str(ROOT/"planning"))
            child=subprocess.run([sys.executable,"-c",script,str(stage)],env=env,timeout=10)
            self.assertEqual(child.returncode,73)
            # Simulate documented pre-server startup recovery; preserve old-byte assertion.
            self.assertTrue(release.recover_pending(stage))
            self.assertEqual(release.previous(stage,{"server.py":None,"entry.js":None}),
                             {"server.py":b"prior","entry.js":b"prior-entry"},
                             "abrupt termination leaves mixed files; no automatic recovery in transaction primitive")

    def test_SUP001_research_action_pins(self):
        import re
        workflow=(ROOT/".github/workflows/a7-research-fixture.yml").read_text()
        refs=re.findall(r"uses:\s+[\w.-]+/[\w.-]+@([^\s]+)",workflow)
        self.assertTrue(refs)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{40}",ref) for ref in refs),
                        "mutable action refs remain in research CI")

if __name__=="__main__":
    unittest.main()
