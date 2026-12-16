"""Independent C005 gates (C002 invariants retained) on integrated source; disposable data only.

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


def bound_request(key="one",goal="Synthetic fixture"):
    d=req(key,goal)
    return dict(d,workflow_version=fixture()["version"],input_digest=digest(d["inputs"]))

def guarded_bridge(root,request=None):
    from integrations.mcp.pilot_backend import PilotBackend,provision_fixture_grant
    import time
    request=request or bound_request()
    token="a"*64
    provision_fixture_grant(root,token,request,time.time()+300)
    backend=PilotBackend(root,token)
    return backend,RuntimeBridge(backend,backend.authorize),request

class IntegratedControls(unittest.TestCase):
    def test_bridge_ledger_scope_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            backend,b,request=guarded_bridge(root)
            r=b.submit("fixture-owner","fixture",request)["run_id"]
            self.assertEqual(b.submit("fixture-owner","fixture",request)["run_id"],r)
            for p,j in (("different","fixture"),("fixture-owner","different")):
                for f in (b.status,b.events,b.artifacts,b.cancel):
                    with self.assertRaises(PermissionError):f(p,j,r)
            with self.assertRaises((ValueError,PermissionError)):
                b.submit("fixture-owner","fixture",bound_request(goal="Changed"))
            with self.assertRaises(PermissionError):
                b.submit("fixture-owner","fixture",dict(request,definition_digest="0"*64))
            with Ledger(root).connection() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0],1)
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
                ticket=dict(device_id=dev,run_id=run,project_id=project,request_id=uid(),generation=1,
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
            w=WorkerJournal(db,dev,policy,stop_authorize=lambda d,p,r,g,o: (d,p,r,g,o)==(dev,project,run,1,"cancel"))
            w.accept(device_id=dev,run_id=run,project_id=project,request_id=uid(),generation=1,
                     deadline=200,lease_until=150,action="fixture.sha256.v1",
                     args={"seed":"fixture-a9","rounds":20},now=100)
            w.advance(run,1,now=101,batch=1)
            revoked=True
            with self.assertRaises(PermissionError):w.advance(run,1,now=102)
            # Local self-stop or separate authenticated stop authority must remain available.
            # The existing API does not provide either independent authority in this scenario.
            with self.assertRaises(ValueError):w.cancel(run,2,now=103)
            self.assertEqual(w.cancel(run,1,now=103),"canceled")
            state=db.execute("SELECT state FROM worker_runs WHERE run_id=?",(run,)).fetchone()[0]
            self.assertIn(state,("canceled","interrupted"),"revoked active work remains busy; independent stop not available")
        finally:db.close()

    def test_SEC003_bridge_binds_exact_submission(self):
        with tempfile.TemporaryDirectory() as root:
            backend,_,expected=guarded_bridge(root)
            seen=[]
            original=backend.authorize
            def auth(p,j,o,t):
                seen.append((o,t))
                return original(p,j,o,t)
            b=RuntimeBridge(backend,auth)
            with patch.object(backend.api,"authorize",side_effect=auth):
                r=b.submit("fixture-owner","fixture",expected)["run_id"]
            targets=[t for o,t in seen if o=="submit"]
            native={k:expected[k] for k in ("workflow_id","definition_digest","idempotency_key","inputs")}
            self.assertIn(digest(expected),targets)
            self.assertIn(native,targets)
            self.assertEqual(len(targets),2)
            for bad in (dict(expected,workflow_version="9.9.9"),dict(expected,input_digest="0"*64),
                        bound_request(goal="changed"),dict(expected,idempotency_key="other")):
                with self.assertRaises((PermissionError,ValueError)):
                    b.submit("fixture-owner","fixture",bad)
            with Ledger(root).connection() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0],1)
                grant=db.execute("SELECT * FROM mcp_pilot_grants").fetchone()
                run=db.execute("SELECT * FROM runs WHERE id=?",(r,)).fetchone()
                self.assertEqual(grant["request_digest"],run["request_digest"])
                self.assertEqual(grant["input_digest"],digest(expected["inputs"]))
                self.assertEqual(grant["workflow_version"],expected["workflow_version"])

    def test_SEC003_dispatch_rechecks_revocation(self):
        from integrations.mcp.pilot_backend import revoke_fixture_grant
        with tempfile.TemporaryDirectory() as root:
            l=Ledger(root)
            auth=lambda *args:True
            for mode in (False,True):
                with self.assertRaises(PermissionError):
                    RuntimeBridge(WorkflowAPI(l,auth,integrated=mode),auth).submit("fixture-owner","fixture",req())
            with l.connection() as db:self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0],0)
            # Historical low-level rows also must remain inert.
            bare=l.submit("fixture-owner","fixture","bare","Synthetic",fixture(),integrated=True)
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertIsNone(Dispatcher(l,"/usr/bin/true").run_next())
                launch.assert_not_called()
            self.assertEqual(l.state(bare)["state"],"failed")
        with tempfile.TemporaryDirectory() as root:
            backend,b,request=guarded_bridge(root)
            r=b.submit("fixture-owner","fixture",request)["run_id"]
            revoke_fixture_grant(root,request["idempotency_key"])
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertIsNone(Dispatcher(Ledger(root),"/usr/bin/true").run_next())
                launch.assert_not_called()
            self.assertEqual(Ledger(root).state(r)["state"],"failed")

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
            # C003 durable journal: exercise documented recovery before checking bytes.
            release.recover_pending(stage)
            self.assertFalse(release.recover_pending(stage))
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


class AdditionalRemediationGates(unittest.TestCase):
    def test_SEC001_legacy_handlers_deny_without_runtime_calls(self):
        import ast
        from unittest.mock import Mock
        tree=ast.parse((ROOT/"gateway/mcp_server.py").read_text())
        names=("agent_status","agent_prompt","agent_resume","agent_review")
        funcs=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name in names]
        self.assertEqual(len(funcs),4)
        for f in funcs:f.decorator_list=[]
        module=ast.fix_missing_locations(ast.Module(body=funcs,type_ignores=[]))
        spy=Mock()
        ns={"r":spy}
        exec(compile(module,"legacy-fixture","exec"),ns)
        for name,args in (("agent_status",("fixture",)),("agent_prompt",("codex","fixture","fixture","synthetic")),("agent_resume",("fixture","fixture","fixture")),("agent_review",("codex","fixture","fixture","synthetic"))):
            with self.assertRaises(PermissionError):ns[name](*args)
        self.assertEqual(spy.mock_calls,[])

    def test_SEC003_guarded_pilot_exact_request_and_revocation(self):
        from integrations.mcp.pilot_backend import PilotBackend,provision_fixture_grant,revoke_fixture_grant
        import time
        with tempfile.TemporaryDirectory() as root:
            request=req()
            request.update(workflow_version=fixture()["version"],input_digest=digest(request["inputs"]))
            token="a"*64
            provision_fixture_grant(root,token,request,time.time()+120)
            with self.assertRaises(PermissionError):PilotBackend(root,"b"*64)
            backend=PilotBackend(root,token)
            b=RuntimeBridge(backend,backend.authorize)
            bad=dict(request,inputs={"goal":"Changed"})
            bad["input_digest"]=digest(bad["inputs"])
            with self.assertRaises(PermissionError):b.submit("fixture-owner","fixture",bad)
            r=b.submit("fixture-owner","fixture",request)["run_id"]
            self.assertEqual(b.submit("fixture-owner","fixture",request)["run_id"],r)
            revoke_fixture_grant(root,request["idempotency_key"])
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertIsNone(Dispatcher(Ledger(root),"/usr/bin/true").run_next())
                launch.assert_not_called()
            self.assertEqual(Ledger(root).state(r)["state"],"failed")

    def test_same_run_guarded_A4_A8_A6_A2_A3_binding(self):
        from integrations.mcp.pilot_backend import PilotBackend,provision_fixture_grant
        import time
        with tempfile.TemporaryDirectory() as root:
            request=req()
            request.update(workflow_version=fixture()["version"],input_digest=digest(request["inputs"]))
            token="a"*64
            provision_fixture_grant(root,token,request,time.time()+120)
            backend=PilotBackend(root,token)
            b=RuntimeBridge(backend,backend.authorize)
            r=b.submit("fixture-owner","fixture",request)["run_id"]
            with Ledger(root).connection() as db:
                link=db.execute("SELECT * FROM integration_links WHERE run_id=?",(r,)).fetchone()
            self.assertIsNotNone(link,"actual guarded A4 pilot did not create A8 integrated run; cannot qualify A6/A2/A3 same-run dispatch")

    def test_SEC004_real_fixture_process_cannot_read_sibling_canary(self):
        # Old unguarded path must now deny before launch. The separate protected
        # gate below still requires real positive inside and negative outside read.
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            canary=p/"outside.txt";canary.write_text("SYNTHETIC-A9")
            receipt=p/"receipt"
            exe=p/"probe"
            exe.write_text("#!"+sys.executable+"\nfrom pathlib import Path\nPath("+repr(str(receipt))+").write_text(Path("+repr(str(canary))+").read_text())\n")
            exe.chmod(0o700)
            l=Ledger(p/"state")
            r=l.submit("fixture-owner","fixture","one","Synthetic",fixture())
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertIsNone(Dispatcher(l,str(exe)).run_next())
                launch.assert_not_called()
            self.assertFalse(receipt.exists())
            self.assertEqual(canary.read_text(),"SYNTHETIC-A9")
            self.assertEqual(l.state(r)["state"],"failed")

    def test_SEC005_direct_jobs_path_denies_before_process_without_grant(self):
        import jobs
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as root:
            fake=Mock()
            fake.MODEL={"codex":"fixture"}
            fake.EFFORT={"codex":{"high"}}
            fake.BAD_ENV=()
            fake.ROOT=Path(root)
            fake.env.return_value={}
            fake.official_billing.return_value=False
            with patch.object(jobs,"r",fake),patch.object(jobs.subprocess,"Popen",side_effect=OSError("fixture no launch")) as launch:
                try:jobs.agent_submit("codex","Synthetic","test","synthetic","high")
                except (PermissionError,ValueError):pass
                launch.assert_not_called()



class ProtectedPreviewGates(unittest.TestCase):
    def test_guarded_real_process_read_containment(self):
        from integrations.mcp.pilot_backend import PilotBackend,provision_fixture_grant
        import time
        with tempfile.TemporaryDirectory() as root:
            p=Path(root); state=p/"state"; state.mkdir(mode=0o700)
            canary=p/"outside.txt"; canary.write_text("SYNTHETIC-A9")
            # Positive control in allocated state, receipt inside that same state.
            inside=state/"inside.txt";inside.write_text("inside")
            receipt=state/"probe.txt"
            exe=p/"probe"
            exe.write_text("#!"+sys.executable+"\nfrom pathlib import Path\nimport json\nout={}\nfor k,p in [('inside',"+repr(str(inside))+"),('outside',"+repr(str(canary))+")]:\n try:Path(p).read_text();out[k]=True\n except OSError:out[k]=False\nPath("+repr(str(receipt))+").write_text(json.dumps(out))\n")
            exe.chmod(0o700)
            request=req()
            request.update(workflow_version=fixture()["version"],input_digest=digest(request["inputs"]))
            token="a"*64
            provision_fixture_grant(state,token,request,time.time()+120)
            b=PilotBackend(state,token)
            run=b.submit("fixture-owner","fixture",request)["run_id"]
            self.assertEqual(Dispatcher(Ledger(state),str(exe)).run_next(),run)
            self.assertTrue(receipt.exists(),"guarded engine probe did not execute")
            import json
            self.assertEqual(json.loads(receipt.read_text()),{"inside":True,"outside":False})
            self.assertEqual(canary.read_text(),"SYNTHETIC-A9")

    def test_production_health_gap_crash_before_live_verification(self):
        # Reproduce the apply transaction/health gap with the actual transaction
        # primitive, not the real service controller. No live changes.
        with tempfile.TemporaryDirectory() as root:
            stage=Path(root)
            (stage/"server.py").write_bytes(b"old")
            script="""import os,sys
from pathlib import Path
import release
root=Path(sys.argv[1])
release.transaction(root,{'server.py':b'new'},lambda:None,lambda old:None,lambda:None)
os._exit(73)
"""
            child=subprocess.run([sys.executable,"-c",script,str(stage)],env=dict(os.environ,PYTHONPATH=str(ROOT/"planning")),timeout=10)
            self.assertEqual(child.returncode,73)
            release.recover_pending(stage)
            self.assertEqual((stage/"server.py").read_bytes(),b"old","unverified candidate survives crash between file commit and live health; production gate")


class ClosureControls(unittest.TestCase):
    def test_production_apply_is_explicitly_disabled(self):
        p=subprocess.run([sys.executable,str(ROOT/"planning/release.py"),"apply"],capture_output=True,text=True,timeout=10)
        self.assertNotEqual(p.returncode,0)
        self.assertIn("Production apply disabled",p.stderr)

    def test_actual_canonical_slot_cancel_and_reuse(self):
        import time
        from dashboard.resource_intelligence import Router
        from workflows.runtime import Dispatcher
        with tempfile.TemporaryDirectory() as root:
            backend,b,request=guarded_bridge(root)
            r=b.submit("fixture-owner","fixture",request)["run_id"]
            dagu=os.environ["DVIR_TEST_DAGU"]
            self.assertTrue(Path(dagu).is_file())
            p=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",root,"--dagu",dagu],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                l=Ledger(root)
                end=time.monotonic()+15
                while time.monotonic()<end:
                    st=l.state(r)
                    if st["integration"]["phase"]=="submitted":break
                    if p.poll() is not None:self.fail(str(st))
                    time.sleep(.02)
                else:self.fail("no submitted canonical task")
                router=Router(l.path)
                try:
                    t,reg,u=resource_fixture()
                    self.assertEqual(router.reserve(t,reg,u,NOW)["reason"],"concurrency_limit")
                    with l.connection() as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM leases WHERE state='reserved'").fetchone()[0],1)
                        lease=db.execute("SELECT lease FROM leases WHERE state='reserved'").fetchone()[0]
                    self.assertFalse(router.release(lease,True))
                    self.assertEqual(b.cancel("fixture-owner","fixture",r)["state"],"cancel_requested")
                    self.assertEqual(p.wait(timeout=20),0)
                    self.assertEqual(l.state(r)["state"],"canceled")
                    with l.connection() as db:
                        self.assertEqual(db.execute("SELECT count(*) FROM leases WHERE state='reserved'").fetchone()[0],0)
                        self.assertEqual(db.execute("SELECT count(*) FROM canonical_terminal_receipts WHERE run=?",(r,)).fetchone()[0],1)
                    self.assertEqual(router.reserve(t,reg,u,NOW)["status"],"reserved")
                finally:router.close()
            finally:
                if p.poll() is None:p.kill();p.wait(timeout=5)


# Preserve old positive stop fixture's OS assertions, but no longer assume
# readiness/Mock jobs can authorize the uncommissioned actual native path.
from workspaces import test_actual_worker_stop as _old_stop
class CanonicalStopControls(_old_stop.ActualStopTests):
    def exercise_real_stop(self,ignore_term,expected_signal):
        import jobs
        self.start_owned(ignore_term)
        with patch.object(self.backend,"readiness",return_value={"eligible":True}), patch.object(jobs,"agent_submit") as dispatch:
            # Even when a synthetic readiness snapshot is favorable, there is
            # no commissioned resolver. No dispatch permission is invented.
            with self.assertRaises(PermissionError):
                self.backend.submit("codex","fixture","fixture","synthetic","high",None)
            self.execution_allowed=False
            with self.assertRaises(PermissionError):
                self.backend.submit("codex","fixture","fixture","synthetic","high",None)
            dispatch.assert_not_called()
        # Same real child + independent stop authority and proof checks as C004.
        with patch.object(self.backend,"admission",side_effect=AssertionError("execute authority consulted")):
            self.assertEqual(self.request(),{"state":"cancel_requested","confirmed":False})
            self.thread.join(timeout=15)
            self.assertFalse(self.thread.is_alive())
            self.assertEqual(self.errors,[])
            self.assertEqual(self.child.returncode,-expected_signal)
            self.assertIsNone(self.sentinel.poll())
            self.assertEqual(self.confirm(),{"state":"outcome_unknown","confirmed":False})
            self.proof=True
            self.assertEqual(self.confirm(),{"state":"canceled","confirmed":True})
            self.assertIsNone(self.sentinel.poll())
            self.assertEqual(self.request()["state"],"terminal_unverified")

if __name__=="__main__":
    unittest.main()
