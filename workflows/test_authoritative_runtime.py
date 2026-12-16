"""Actual guarded A4 backend through Dagu, no native provider."""
import os
import pathlib
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from integrations.mcp.pilot_backend import (PilotBackend, provision_fixture_grant,
    revoke_fixture_grant, PRINCIPAL, PROJECT)
from workflows.contract import digest
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.runtime import Dispatcher

DAGU=os.environ.get("DVIR_TEST_DAGU","/opt/homebrew/bin/dagu")

class AuthoritativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token=secrets.token_hex(32)
        self.l=Ledger(self.tmp.name)
        d=fixture()
        self.req={"workflow_id":d["id"],"workflow_version":d["version"],
            "definition_digest":digest(d),"input_digest":digest({"goal":"Synthetic C003"}),
            "idempotency_key":"c003","inputs":{"goal":"Synthetic C003"}}
        provision_fixture_grant(self.tmp.name,self.token,self.req,time.time()+300)
        self.b=PilotBackend(self.tmp.name,self.token)
        self.r=self.b.submit(PRINCIPAL,PROJECT,self.req)["run_id"]

    def test_no_grant_no_dispatch_or_step(self):
        import uuid
        from workflows.runtime import execute_step,BLOCKED
        with tempfile.TemporaryDirectory() as root:
            bare=Ledger(root)
            run=bare.submit(PRINCIPAL,PROJECT,"bare","Synthetic",fixture(),integrated=True)
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertIsNone(Dispatcher(bare,DAGU).run_next())
                launch.assert_not_called()
            token=uuid.uuid4().hex
            with bare.tx() as db:db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,run))
            self.assertEqual(execute_step(bare,run,token,"plan"),BLOCKED)
            self.assertIsNone(bare.state(run)["nodes"][0]["output"])

    def test_granted_run_without_lease_cannot_execute(self):
        import uuid
        from workflows.runtime import execute_step,BLOCKED
        token=uuid.uuid4().hex
        with self.l.tx() as db:
            db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(token,uuid.uuid4().hex,self.r))
        self.assertEqual(execute_step(self.l,self.r,token,"plan"),BLOCKED)
        self.assertEqual(self.l.state(self.r)["nodes"][0]["attempts"],0)

    def test_expired_queue_terminal_no_process(self):
        with self.l.tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET expires=0")
        with patch("workflows.runtime.subprocess.Popen") as launch:
            self.assertIsNone(Dispatcher(self.l,DAGU).run_next())
            launch.assert_not_called()
        self.assertEqual(self.l.state(self.r)["state"],"failed")
        with self.l.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM synthetic_tasks").fetchone()[0],0)

    def test_grant_expires_after_admission_before_popen(self):
        from workflows.integrated_fixture import prepare
        def expire_after_prepare(ledger,run,token):
            prepare(ledger,run,token)
            with ledger.tx() as db:
                db.execute("UPDATE mcp_pilot_grants SET expires=0")
        with patch("workflows.integrated_fixture.prepare",side_effect=expire_after_prepare):
            with patch("workflows.runtime.subprocess.Popen") as launch:
                self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
                launch.assert_not_called()
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"failed",s)
        self.assertEqual(s["integration"]["release_state"],"released")
        self.assertIsNone(s["nodes"][-1]["output"])

    def test_revocation_between_step_and_receipt(self):
        import uuid
        from workflows.runtime import execute_step, BLOCKED, fixture_action
        from workflows.integrated_fixture import reserve_canonical
        token=uuid.uuid4().hex
        engine=uuid.uuid4().hex
        with self.l.tx() as db:
            db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(token,engine,self.r))
            reserve_canonical(self.l,db,self.r,token,engine)
        def revoke_after_compute(*args):
            output=fixture_action(*args)
            revoke_fixture_grant(self.tmp.name,self.req["idempotency_key"])
            return output
        with patch("workflows.runtime.fixture_action",side_effect=revoke_after_compute):
            self.assertEqual(execute_step(self.l,self.r,token,"plan"),BLOCKED)
        s=self.l.state(self.r)
        self.assertEqual(s["nodes"][0]["attempts"],1)
        self.assertIsNone(s["nodes"][0]["output"])
        self.assertFalse(any(e["kind"]=="node_succeeded" for e in s["events"]))

    @unittest.skipUnless(pathlib.Path(DAGU).is_file(),"Dagu unavailable")
    def test_actual_guarded_success(self):
        self.assertEqual(self.b.submit(PRINCIPAL,PROJECT,self.req)["run_id"],self.r)
        self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
        s=self.b.status(PRINCIPAL,PROJECT,self.r)
        self.assertEqual(s["state"],"succeeded",s)
        self.assertEqual(s["execution_mode"],"integrated-fixture")
        self.assertEqual(s["integration"]["resource_contract"],"a6-canonical-v1")
        with self.l.connection() as db:
            binding=db.execute("SELECT * FROM resource_run_bindings WHERE run=?",(self.r,)).fetchone()
            grant=db.execute("SELECT * FROM mcp_pilot_grants WHERE request_key='c003'").fetchone()
            row=db.execute("SELECT * FROM runs WHERE id=?",(self.r,)).fetchone()
            lease=db.execute("SELECT * FROM leases WHERE task=?",(binding["task"],)).fetchone()
            self.assertEqual(binding["request_digest"],grant["request_digest"])
            self.assertEqual(binding["request_digest"],row["request_digest"])
            self.assertEqual(binding["task"],s["integration"]["task_id"])
            self.assertEqual(binding["native_task"],s["integration"]["provider_task_id"])
            self.assertEqual(binding["turn"],s["integration"]["turn_id"])
            self.assertEqual(binding["lease"],lease["lease"])
            self.assertEqual(binding["state"],lease["state"])
            self.assertEqual(lease["state"],"released")
            receipt=db.execute("SELECT * FROM canonical_terminal_receipts WHERE run=?",(self.r,)).fetchone()
            for key in ("run","task","lease","fence","engine"):
                self.assertEqual(receipt[key],binding[key])
            self.assertEqual(receipt["terminal_state"],"succeeded")
        self.assertEqual(s["integration"]["release_state"],"released")
        self.assertEqual(s["nodes"][-1]["output"]["artifact"]["task_id"],s["integration"]["task_id"])
        self.assertEqual(len(self.b.artifacts(PRINCIPAL,PROJECT,self.r,0,50)["items"]),6)
        ev=self.l.state(self.r)["events"]
        kinds=[e["kind"] for e in ev]
        self.assertLess(kinds.index("resource_reserved"),kinds.index("node_started"))
        self.assertLess(kinds.index("node_succeeded",kinds.index("agent_artifact_verified")),kinds.index("resource_released"))

    @unittest.skipUnless(pathlib.Path(DAGU).is_file(),"Dagu unavailable")
    def test_revocation_during_agent_stops_and_releases(self):
        p=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",self.tmp.name,"--dagu",DAGU],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end=time.monotonic()+15
            while time.monotonic()<end:
                s=self.l.state(self.r)
                if s["integration"]["phase"]=="submitted":break
                if p.poll() is not None:self.fail(str(s))
                time.sleep(.02)
            else:self.fail("no task observed")
            revoke_fixture_grant(self.tmp.name,self.req["idempotency_key"])
            self.assertEqual(p.wait(timeout=20),0)
            s=self.l.state(self.r)
            self.assertEqual(s["state"],"failed",s)
            self.assertIsNone(s["nodes"][-1]["output"])
            self.assertEqual(s["integration"]["release_state"],"released")
            with self.l.connection() as db:
                receipt=db.execute("SELECT * FROM canonical_terminal_receipts WHERE run=?",(self.r,)).fetchone()
                binding=db.execute("SELECT * FROM resource_run_bindings WHERE run=?",(self.r,)).fetchone()
                for key in ("run","task","lease","fence","engine"):
                    self.assertEqual(receipt[key],binding[key])
                self.assertEqual(receipt["terminal_state"],"failed")
            if (pathlib.Path(__file__).resolve().parents[1]/"workspaces/worker_process_stop.py").is_file():
                self.assertIn("a3_fixture_stop_confirmed",[e["kind"] for e in s["events"]])
            with self.assertRaises(PermissionError):
                self.b.status(PRINCIPAL,PROJECT,self.r)
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)

    @unittest.skipUnless(pathlib.Path(DAGU).is_file(),"Dagu unavailable")
    def test_terminal_proof_denied_retains_same_lease_and_no_retry(self):
        # Real Dagu and all actual nodes; inject only denial of independent
        # termination evidence. It must not create a receipt or free a slot.
        with patch("workspaces.execution_containment.FixtureDomain.quiescent",return_value=False):
            self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
        state=self.l.state(self.r)
        self.assertEqual(state["state"],"outcome_unknown")
        self.assertEqual(state["integration"]["release_state"],"reserved")
        with self.l.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM canonical_terminal_receipts WHERE run=?",(self.r,)).fetchone()[0],0)
            self.assertEqual(db.execute("SELECT count(*) FROM synthetic_tasks WHERE run_id=?",(self.r,)).fetchone()[0],1)
        with patch("workflows.runtime.subprocess.Popen") as launch:
            self.assertIsNone(Dispatcher(Ledger(self.tmp.name),DAGU).run_next())
            launch.assert_not_called()

    @unittest.skipUnless(pathlib.Path(DAGU).is_file(),"Dagu unavailable")
    def test_guarded_dispatch_crash_preserves_effect_boundary(self):
        p=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",self.tmp.name,"--dagu",DAGU],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end=time.monotonic()+15
            while time.monotonic()<end:
                s=self.l.state(self.r)
                if s["integration"]["phase"]=="submitted":break
                if p.poll() is not None:self.fail(str(s))
                time.sleep(.02)
            else:self.fail("no acknowledged task")
            p.kill();p.wait(timeout=5)
            canonical=s["integration"]["resource_contract"]=="a6-canonical-v1"
            result=Dispatcher(Ledger(self.tmp.name),DAGU).run_next()
            restored=self.l.state(self.r)
            if canonical:
                # A6 new fence cannot be transferred without independent
                # old-engine quiescence. Fail closed, retain the same lease.
                self.assertIsNone(result)
                self.assertEqual(restored["state"],"outcome_unknown")
                self.assertEqual(restored["integration"]["release_state"],"reserved")
            else:
                self.assertEqual(result,self.r)
                self.assertEqual(restored["state"],"succeeded")
            with self.l.connection() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM synthetic_tasks").fetchone()[0],1)
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)

if __name__=="__main__":unittest.main(verbosity=2)
