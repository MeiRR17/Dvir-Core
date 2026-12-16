"""A2 regression coverage on the guarded A4/A6/A8 canonical fixture.

No native provider, no alternate resource DB, no direct unguarded submission.
The test-only local claim simulates the trusted dispatcher transaction with
actual pilot grant and canonical reserve; process tests live in A8.
The old two-turn fixture is still covered by RuntimeAdapter's independent
session/resume test; the canonical P01 deliberately admits exactly one turn.
"""
import secrets
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from gateway.a2_runtime_adapter import RuntimeAdapter
from gateway.a2_fixture_binding import FixtureBinding
from gateway.test_a2_runtime_adapter import Fixture,Tests as AdapterTests
from integrations.mcp.pilot_backend import (
    PilotBackend,provision_fixture_grant,revoke_fixture_grant,PRINCIPAL as P,PROJECT as J)
from workflows.ledger import Ledger
from workflows.api import WorkflowAPI
from workflows.library import fixture
from workflows.contract import digest
from workflows.integrated_fixture import (
    reserve_canonical,assert_canonical,prepare,execute,settle,settle_canonical,
    _adapter,mark,task_id,SyntheticProvider,Uncertain)
from dashboard.resource_final_admission import AdmissionDenied

# Avoid collecting imported unittest classes twice.
del AdapterTests

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.ledger=Ledger(self.root)
        self.credential=secrets.token_hex(32)
    def submit(self,key):
        d=fixture()
        req={"workflow_id":d["id"],"workflow_version":d["version"],
             "definition_digest":digest(d),"idempotency_key":key,
             "inputs":{"goal":"bounded fixture"}}
        req["input_digest"]=digest(req["inputs"])
        provision_fixture_grant(self.root,self.credential,req,time.time()+120)
        b=PilotBackend(self.root,self.credential)
        run=b.submit(P,J,req)["run_id"]
        self.assertEqual(b.submit(P,J,req)["run_id"],run)
        return run,b,req
    def claim(self,run):
        t,e=uuid.uuid4().hex,uuid.uuid4().hex
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=? AND state='queued'",(t,e,run))
            reserve_canonical(self.ledger,db,run,t,e)
        prepare(self.ledger,run,t)
        return t,e
    def active(self):
        with self.ledger.connection() as db:
            return db.execute("SELECT COUNT(*) FROM leases WHERE state='reserved'").fetchone()[0]
    def count_submits(self,run):
        with self.ledger.connection() as db:
            return db.execute("SELECT COUNT(*) FROM synthetic_tasks WHERE run_id=?",(run,)).fetchone()[0]
    def finish(self,run,t,e,state):
        # Test-only no-OS-child fixture terminal receipt. The real Dagu/A3
        # test independently covers process exit; never a native attestation.
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state=? WHERE id=?",(state,run))
            return settle_canonical(self.ledger,db,run,t,e,owned_engine_exited=True)
    def test_two_turns_reopen_and_replay(self):
        r,b,_=self.submit("one");t,e=self.claim(r)
        result=execute(self.ledger,r,t,"bounded fixture")
        # Reopen actual A2 ledger and replay the same completed canonical turn.
        self.ledger=Ledger(self.root)
        self.assertEqual(execute(self.ledger,r,t,"bounded fixture"),result)
        s=self.ledger.state(r)["integration"];a=_adapter(self.ledger,r,t)
        turn=a.reconcile(s["session_id"])["turn"]
        self.assertEqual(turn["status"],"completed")
        self.assertEqual(turn["task"],task_id(r))
        self.assertEqual(self.count_submits(r),1)
        # P01 only grants one exact turn; a different follow-up cannot
        # reuse that grant. Generic two-turn same-session resume is tested
        # by test_a2_runtime_adapter.test_same_session_resume_and_restart.
        with self.assertRaises(PermissionError):
            a.resume(s["session_id"],"followup","C002 synthetic fixture","second")
        self.assertEqual(self.count_submits(r),1)
        page=b.events(P,J,r,0,2)
        tail=b.events(P,J,r,page["next_cursor"],100)
        self.assertTrue(any(x["kind"]=="agent_observation" and x["payload"]["state"]=="completed" for x in tail["items"]))
        seq=[x["seq"] for x in page["items"]+tail["items"]]
        self.assertEqual(len(set(seq)),len(seq))
        self.assertTrue(self.finish(r,t,e,"succeeded"))
        self.assertEqual(self.active(),0)
    def test_one_lease_and_revoked_cancel(self):
        r,b,req=self.submit("one");t,e=self.claim(r)
        # Arrange an acknowledged real synthetic task using the exact
        # canonical session and receipt path, then revoke before completion.
        original=SyntheticProvider.status
        def cancel_after_ack(provider,tid):
            with self.ledger.connection() as db:
                row=db.execute("SELECT phase FROM integration_links WHERE run_id=?",(r,)).fetchone()
            if row[0]=="submitted":
                revoke_fixture_grant(self.root,req["idempotency_key"])
                raise Uncertain("test revocation after exact acknowledgement")
            return original(provider,tid)
        with patch.object(SyntheticProvider,"status",cancel_after_ack):
            with self.assertRaises((Uncertain,PermissionError)):
                execute(self.ledger,r,t,"bounded fixture")
        r2,_,_=self.submit("two")
        with self.assertRaises(AdmissionDenied):self.claim(r2)
        self.assertEqual(self.active(),1)
        with self.assertRaises((Uncertain,PermissionError)):
            execute(self.ledger,r,t,"bounded fixture")
        self.assertEqual(self.count_submits(r),1)
        # Revoked grant cannot authorize execution, but owned cleanup must
        # still be able to cancel and reconcile the existing exact task.
        self.assertTrue(settle(self.ledger,r,t))
        self.assertEqual(self.active(),1)
        self.assertTrue(self.finish(r,t,e,"failed"))
        self.assertEqual(self.active(),0)
        self.claim(r2)
        self.assertEqual(self.active(),1)
    def test_unknown_retains_lease(self):
        r,_,_=self.submit("one");t,e=self.claim(r)
        with self.ledger.tx() as db:
            db.execute("UPDATE integration_links SET fault='lost_ack' WHERE run_id=?",(r,))
        with self.assertRaises(TimeoutError):
            execute(self.ledger,r,t,"bounded fixture")
        l=self.ledger.state(r)["integration"];a=_adapter(self.ledger,r,t)
        self.assertEqual(a.reconcile(l["session_id"])["turn"]["status"],"outcome_unknown")
        self.assertFalse(settle(self.ledger,r,t))
        self.assertEqual(self.active(),1)
        with self.assertRaises(Uncertain):execute(self.ledger,r,t,"bounded fixture")
        self.assertEqual(self.count_submits(r),1)
        r2,_,_=self.submit("two")
        with self.assertRaises(AdmissionDenied):self.claim(r2)
    def test_denials(self):
        r,b,req=self.submit("one")
        # The retired direct WorkflowAPI is forbidden, not restored.
        with self.assertRaises(PermissionError):
            WorkflowAPI(self.ledger,lambda *args:True).submit(P,J,{k:req[k] for k in ("workflow_id","definition_digest","idempotency_key","inputs")})
        with self.assertRaises(PermissionError):b.submit("other",J,req)
        t,e=self.claim(r)
        with self.assertRaises(Uncertain):prepare(self.ledger,r,uuid.uuid4().hex)
        self.assertEqual(self.count_submits(r),0)
        self.assertEqual(self.active(),1)
    def test_fresh_evidence_and_exact_turn_authorization(self):
        r,_,_=self.submit("one");t,e=self.claim(r)
        p=SyntheticProvider(self.ledger,r,t)
        # Fixed fixture requires exact approved goal and active lease.
        with self.assertRaises(PermissionError):
            p.submit("codex","different goal","C002 synthetic fixture","synthetic","high",None)
        with self.ledger.tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET expires=0 WHERE request_key='one'")
        with self.assertRaises((Uncertain,PermissionError)):execute(self.ledger,r,t,"bounded fixture")
        self.assertEqual(self.count_submits(r),0)
        self.assertEqual(self.active(),1)
    def test_native_backend_refused(self):
        p=Fixture();p.capabilities=lambda:{"fixture":False}
        a=RuntimeAdapter(self.root/"sessions",p)
        with self.assertRaises(PermissionError):
            FixtureBinding(self.ledger,a,None,None,None)

if __name__=="__main__":unittest.main()
