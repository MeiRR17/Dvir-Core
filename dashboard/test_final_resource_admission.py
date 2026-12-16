import tempfile
import time
import unittest
import uuid
from pathlib import Path
from dashboard.resource_final_admission import CanonicalAdmission, NativeGate
from dashboard.resource_admission import AdmissionDenied, FIXTURE_DIGEST
from dashboard.resource_intelligence import VERSION
from dashboard.resource_admission import SharedAdmission
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.contract import canonical,digest
from integrations.mcp.pilot_backend import SCHEMA

class CanonicalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(self.tmp.name)
        self.worker={"id":"w","authorized":True,"available":True,"observed_at":time.time(),
            "capabilities":["fixture"],"data_classes":["synthetic"],"disk_free_bytes":100*1024**3,
            "memory_free_percent":90,"cpu_busy_percent":10}
        self.allowed=True
        self.gate=CanonicalAdmission(self.ledger.path,lambda:{"schema_version":VERSION,"workers":[self.worker],
             "providers":[],"approvals":[]},lambda:{"schema_version":"usage.v1","observations":[]},
             lambda op,ctx:self.allowed)
        self.r,self.f,self.e=self.make_run()
    def tearDown(self):self.tmp.cleanup()
    def make_run(self):
        run=self.ledger.submit("fixture-owner","fixture",uuid.uuid4().hex,"Synthetic",fixture(),integrated=True)
        fence,engine=uuid.uuid4().hex,uuid.uuid4().hex
        with self.ledger.tx() as db:
            db.execute(SCHEMA)
            row=db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
            db.execute("INSERT INTO mcp_pilot_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                (row["request_key"],"0"*64,row["principal"],row["project"],fixture()["id"],fixture()["version"],
                 row["definition_digest"],digest({"goal":row["goal"]}),row["request_digest"],row["goal"],row["definition"],time.time()+600))
            db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(fence,engine,run))
        return run,fence,engine
    def reserve(self,r=None):
        with self.ledger.tx() as db:return self.gate.reserve_fixture_in_transaction(db,*(r or (self.r,self.f,self.e)),"w")
    def test_atomic_and_busy(self):
        with self.assertRaises(RuntimeError):
            with self.ledger.tx() as db:
                self.gate.reserve_fixture_in_transaction(db,self.r,self.f,self.e,"w")
                raise RuntimeError("rollback")
        with self.ledger.connection() as db:
            self.assertIsNone(db.execute("SELECT lease_id FROM integration_links WHERE run_id=?",(self.r,)).fetchone()[0])
        self.reserve()
        r=self.make_run()
        with self.assertRaises(AdmissionDenied):self.reserve(r)
        with self.ledger.tx() as db:
            self.assertEqual(self.gate.assert_fixture_in_transaction(db,self.r,self.f,self.e)["provider"],"fixture")
    def test_parallel_connections_one_slot(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        runs=[(self.r,self.f,self.e),self.make_run()]
        barrier=Barrier(2)
        def claim(r):
            barrier.wait(timeout=5)
            try:return self.reserve(r)["status"]
            except AdmissionDenied:return "denied"
        with ThreadPoolExecutor(max_workers=2) as ex:
            results=list(ex.map(claim,runs))
        self.assertEqual(sorted(results),["denied","reserved"])
        self.assertEqual(len(self.gate.active()),1)
    def test_missing_grant_and_wrong_fence(self):
        with self.assertRaises(AdmissionDenied):
            self.reserve((self.r,"0"*32,self.e))
        with self.ledger.tx() as db:db.execute("DELETE FROM mcp_pilot_grants")
        with self.assertRaises(AdmissionDenied):self.reserve()
        with self.ledger.connection() as db:
            self.assertIsNone(db.execute("SELECT lease_id FROM integration_links WHERE run_id=?",(self.r,)).fetchone()[0])
    def test_stale_revoked_and_binding(self):
        self.worker["observed_at"]-=121
        with self.assertRaises(AdmissionDenied):self.reserve()
        self.worker["observed_at"]=time.time()
        self.reserve()
        with self.ledger.tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET revoked=1")
            with self.assertRaises(AdmissionDenied):self.gate.assert_fixture_in_transaction(db,self.r,self.f,self.e)
    def test_unknown_and_verified_terminal(self):
        self.reserve()
        reopened=CanonicalAdmission(self.ledger.path,self.gate.registry,self.gate.usage,self.gate.authorize)
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='outcome_unknown' WHERE id=?",(self.r,))
            self.assertFalse(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
            db.execute("UPDATE runs SET state='canceled' WHERE id=?",(self.r,))
            self.assertFalse(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:False))
            self.assertTrue(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
        self.assertEqual(reopened.active(),[])
        self.assertEqual(self.reserve(self.make_run())["status"],"reserved")
    def test_canonical_generic_release_denied(self):
        from dashboard.resource_intelligence import Router
        import sqlite3
        decision=self.reserve()
        r=Router(self.ledger.path)
        try:
            self.assertFalse(r.release(decision["lease"],confirmed_terminal=True))
            self.assertFalse(self.gate.settle(decision["task"],{},lambda _:True))
            with self.assertRaises(sqlite3.IntegrityError):
                r.db.execute("UPDATE leases SET state='released' WHERE lease=?",(decision["lease"],))
        finally:r.close()
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='canceled' WHERE id=?",(self.r,))
            self.assertFalse(self.gate.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:False))
            self.assertTrue(self.gate.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
            receipt=db.execute("SELECT lease,run,fence,engine FROM canonical_terminal_receipts").fetchone()
            self.assertEqual(tuple(receipt),(decision["lease"],self.r,self.f,self.e))
        self.assertEqual(self.gate.active(),[])
    def test_cancel_requested_holds(self):
        self.reserve()
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='cancel_requested' WHERE id=?",(self.r,))
            self.assertFalse(self.gate.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
        self.assertEqual(len(self.gate.active()),1)

class NativeTests(unittest.TestCase):
    def native_fixture(self,d):
        from unittest.mock import Mock
        now=time.time()
        w={"id":"w","authorized":True,"available":True,"observed_at":now,
           "capabilities":["coding"],"data_classes":["synthetic"],"disk_free_bytes":100*1024**3,
           "memory_free_percent":80,"cpu_busy_percent":5}
        p={"id":"codex","authorized":True,"auth_mode":"subscription","observed_at":now,
           "billing_observed_at":now,"extra_billing_disabled":True,"quota_pool_id":"codex",
           "capabilities":["coding"],"data_classes":["synthetic"]}
        a={"approved":True,"project":"fixture","worker":"w","provider":"codex","capability":"coding",
           "data_class":"synthetic","expires_at":now+300,"extra_spend_usd":0}
        registry={"schema_version":VERSION,"workers":[w],"providers":[p],"approvals":[a]}
        usage={"schema_version":"usage.v1","auth_mode":"chatgpt","plan":"plus",
          "credit_state":{"hasCredits":False,"unlimited":False},"observations":[
          {"provider":"codex","scope":"account","source":"codex_app_server","quota_pool_id":"codex",
           "metric":"used_percent","unit":"percent","evidence":"quota","observed_at":now,
           "window_minutes":m,"window_end":now+600,"value":5} for m in (300,10080)]}
        g=SharedAdmission(Path(d)/"shared.sqlite",lambda:registry,lambda:usage,lambda *args:True)
        from gateway.a2_runtime_adapter import digest as request_digest
        task={"id":"native-test","project":"fixture","capability":"coding","data_class":"synthetic","extra_spend_usd":0}
        ctx={"project":"fixture","worker":"w","provider":"codex","scope":"synthetic","model":"fixture-model",
             **{k:str(uuid.uuid4()) for k in ("run_id","session_id","turn_id","device_id")},"fence":uuid.uuid4().hex}
        req={"provider":"codex","scope":"synthetic","model":"fixture-model","effort":"high","previous_task":None,
             "request_digest":request_digest("fixture","reason","synthetic","high",None)}
        billing=Mock(return_value=False);quiescent=Mock(return_value=False)
        authority=Mock(return_value=True)
        n=NativeGate(g,task,ctx,req,authority,billing,quiescent)
        return n,g,task,ctx,req,billing,quiescent,authority,registry,usage

    def test_exact_native_gate_receipt_and_terminal_proof(self):
        from unittest.mock import Mock
        from gateway.a2_runtime_adapter import ExistingGateway
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            now=time.time()
            r=Mock();r.MODEL={"codex":"fixture-model"};r.BAD_ENV=()
            r.auth.return_value={"ok":True};r.official_billing=billing
            r.agent_usage.return_value={"auth":"chatgpt","plan":"plus","ordinary_usage_allowed":True,
                "credits_present":False,"quota_exhausted":False,"checked_at":now}
            jobs=Mock()
            backend=ExistingGateway(r,jobs,n)
            with self.assertRaises(PermissionError):backend.submit("codex","fixture","reason","synthetic","high",None)
            self.assertEqual(g.active(),[])
            billing.return_value=True
            with self.assertRaises(PermissionError):backend.submit("codex","changed","reason","synthetic","high",None)
            self.assertEqual(g.active(),[])
            # This is an isolated mock of the future A2 trusted composition,
            # not the real gateway worker or a commissioned provider.
            def submit(*args):
                self.assertEqual(len(g.active()),1)
                tid=str(uuid.uuid4())
                self.assertFalse(n.claim("provider",req,tid))
                self.assertFalse(n.claim("launch",{**req,"scope":"public"},tid))
                self.assertTrue(n.claim("launch",req,tid))
                self.assertFalse(n.claim("launch",req,tid))
                self.assertFalse(n.claim("worker",req,str(uuid.uuid4())))
                self.assertTrue(n.claim("worker",req,tid))
                billing.return_value=False
                self.assertFalse(n.claim("provider",req,tid))
                billing.return_value=True
                self.assertTrue(n.claim("provider",req,tid))
                self.assertFalse(n.claim("provider",req,tid))
                return {"task_id":tid}
            jobs.agent_submit.side_effect=submit
            result=backend.submit("codex","fixture","reason","synthetic","high",None)
            jobs.agent_submit.assert_called_once()
            t={"id":ctx["turn_id"],"session":ctx["session_id"],"task":result["task_id"],"status":"completed"}
            self.assertFalse(n.settle(lambda:t)) # no durable receipt yet
            self.assertTrue(n.bind_receipt(lambda:t))
            self.assertFalse(n.bind_receipt(lambda:{**t,"task":str(uuid.uuid4())}))
            from dashboard.resource_intelligence import Router
            import sqlite3
            lease=g.active()[0]["lease"]
            router=Router(g.path)
            try:
                self.assertFalse(router.release(lease,confirmed_terminal=True))
                self.assertFalse(g.settle(task["id"],{},lambda _:True))
                with self.assertRaises(sqlite3.IntegrityError):
                    router.db.execute("UPDATE leases SET state='released' WHERE lease=?",(lease,))
            finally:router.close()
            self.assertFalse(n.settle(lambda:t)) # no independent quiescence
            self.assertFalse(n.settle(lambda:{**t,"status":"outcome_unknown"}))
            self.assertFalse(n.settle(lambda:{**t,"task":str(uuid.uuid4())}))
            self.assertEqual(len(g.active()),1)
            quiescent.return_value=True
            self.assertTrue(n.settle(lambda:t))
            self.assertEqual(g.active(),[])

    def test_prepare_and_exact_a3_terminal_binding(self):
        import subprocess,sys
        from workspaces.owned_process_tree import OwnedProcessGroup
        from unittest.mock import Mock,patch
        import gateway.runtime as native_runtime
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            billing.return_value=True
            req={**req,"model":native_runtime.MODEL["codex"]}
            ctx={**ctx,"model":req["model"]}
            n=NativeGate(g,task,ctx,req,authority,billing,quiescent)
            # Only the missing trusted issuer is replaced in this test. The
            # existing A2 interlock executes real prepare and durable claims.
            with patch.object(native_runtime,"resolve_native_gate",return_value=n):
                self.assertIs(native_runtime.require_native_execution("prepare",req,None),n)
                self.assertTrue(n(req))
                tid=str(uuid.uuid4())
                with self.assertRaises(PermissionError):
                    native_runtime.require_native_execution("prepare",req,tid)
                self.assertIs(native_runtime.require_native_execution("launch",req,tid),n)
                self.assertIs(native_runtime.require_native_execution("worker",req,tid),n)
                self.assertIs(native_runtime.require_native_execution("prepare",req,tid),n)
                with self.assertRaises(PermissionError):
                    native_runtime.require_native_execution("prepare",req,str(uuid.uuid4()))
                self.assertIs(native_runtime.require_native_execution("provider",req,tid),n)
                with self.assertRaises(PermissionError):
                    native_runtime.require_native_execution("provider",req,tid)
            self.assertFalse(n.prepare(req,{}) )
            self.assertFalse(n.prepare({**req,"scope":"public"}))
            self.assertFalse(n.prepare(req,tid))
            self.assertEqual(len(g.active()),1)
            # Fixed synthetic child only: no provider or credential access.
            p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(10)"],start_new_session=True)
            group=OwnedProcessGroup(p)
            try:
                with self.assertRaises(AdmissionDenied):n.terminal_binding(str(uuid.uuid4()))
                proof=n.terminal_binding(tid)
                self.assertEqual(proof["lease"],g.active()[0]["lease"])
                containment=Mock(return_value=False) # explicit synthetic test evidence only
                n.bind_terminal_verifier(tid,group,containment)
                with self.assertRaises(AdmissionDenied):n.bind_terminal_verifier(tid,group,containment)
                turn={"id":ctx["turn_id"],"session":ctx["session_id"],"task":tid,"status":"completed"}
                self.assertTrue(n.bind_receipt(lambda:turn))
                self.assertFalse(n.settle(lambda:turn))
                group.stop(grace=.1)
                self.assertFalse(n.settle(lambda:turn))
                self.assertEqual(len(g.active()),1)
                containment.return_value=True
                self.assertTrue(n.settle(lambda:turn))
                self.assertEqual(g.active(),[])
            finally:
                if group.group_exit is None:
                    # Test-only cleanup of the exact bounded synthetic child.
                    # Never turn a cleanup wait into a terminal admission proof.
                    p.wait(timeout=12)

    def test_revocation_and_stale_quota_between_claims(self):
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            billing.return_value=True
            self.assertTrue(n(req))
            tid=str(uuid.uuid4())
            self.assertTrue(n.claim("launch",req,tid))
            authority.return_value=False
            self.assertFalse(n.claim("worker",req,tid))
            authority.return_value=True
            self.assertTrue(n.claim("worker",req,tid))
            usage["observations"][0]["observed_at"]-=61
            self.assertFalse(n.claim("provider",req,tid))
            self.assertEqual(len(g.active()),1)
            self.assertFalse(g.settle(task["id"],{},lambda _:True))

    def test_expired_claim_retained_after_restart(self):
        from dashboard.resource_intelligence import Router
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            billing.return_value=True
            self.assertTrue(n(req))
            tid=str(uuid.uuid4())
            self.assertTrue(n.claim("launch",req,tid))
            r=Router(g.path)
            try:
                r.db.execute("UPDATE native_launch_claims SET expires=?",(time.time()-1,))
            finally:r.close()
            reopened=NativeGate(g,task,ctx,req,authority,billing,quiescent)
            self.assertFalse(reopened.claim("worker",req,tid))
            self.assertFalse(reopened(req))
            self.assertEqual(len(g.active()),1)
            self.assertFalse(reopened.settle(lambda:{"id":ctx["turn_id"],"session":ctx["session_id"],
                "task":tid,"status":"failed"}))

    def test_native_and_fixture_share_one_slot(self):
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            registry["workers"][0]["capabilities"].append("fixture")
            billing.return_value=True
            self.assertTrue(n(req))
            with self.assertRaises(AdmissionDenied):
                g.reserve_fixture("fixture-other",{"project":"fixture","worker":"w",
                    "definition_digest":FIXTURE_DIGEST})
            self.assertEqual(len(g.active()),1)

    def test_native_receipt_conflict_rolls_back_new_lease(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            n,g,task,ctx,req,billing,quiescent,authority,registry,usage=self.native_fixture(d)
            billing.return_value=True
            self.assertTrue(n(req))
            tid=str(uuid.uuid4())
            for stage in ("launch","worker","provider"):
                self.assertTrue(n.claim(stage,req,tid))
            turn={"id":ctx["turn_id"],"session":ctx["session_id"],"task":tid,"status":"completed"}
            self.assertTrue(n.bind_receipt(lambda:turn))
            quiescent.return_value=True
            self.assertTrue(n.settle(lambda:turn))
            # Reusing an existing turn identity is not a new authorized attempt.
            duplicate=NativeGate(g,{**task,"id":"another-task"},ctx,req,authority,billing,quiescent)
            with self.assertRaises(sqlite3.IntegrityError):duplicate(req)
            self.assertEqual(g.active(),[])

if __name__=="__main__":unittest.main()
