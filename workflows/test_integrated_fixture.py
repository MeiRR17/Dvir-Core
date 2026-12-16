"""Actual Dagu + A4/A2/A6/A9 C002 fixture; no live provider."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from workflows.api import WorkflowAPI
from workflows.contract import digest
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.runtime import Dispatcher
from workflows.integrated_fixture import task_id
from integrations.mcp.runtime_bridge import RuntimeBridge

DAGU=os.environ.get("DVIR_TEST_DAGU","/opt/homebrew/bin/dagu")

@unittest.skipUnless(Path(DAGU).is_file(),"native Dagu missing")
class IntegratedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="dvir-c002-")
        self.l=Ledger(self.tmp.name)
        self.auth=lambda p,j,o,t:p=="fixture-owner" and j=="fixture"
        import secrets
        from integrations.mcp.pilot_backend import PilotBackend,provision_fixture_grant
        self.token=secrets.token_hex(32)
        self.p,self.j="fixture-owner","fixture"
        self.req={"workflow_id":"P01-fixture","workflow_version":fixture()["version"],"definition_digest":digest(fixture()),
                  "input_digest":digest({"goal":"Synthetic integrated report"}),
                  "idempotency_key":"c002","inputs":{"goal":"Synthetic integrated report"}}
        provision_fixture_grant(self.tmp.name,self.token,self.req,time.time()+300)
        self.b=RuntimeBridge(PilotBackend(self.tmp.name,self.token),self.auth)
        self.r=self.b.submit(self.p,self.j,self.req)["run_id"]
        self.children=[]
    def tearDown(self):
        for p in self.children:
            if p.poll() is None:p.kill();p.wait(timeout=10)
        self.tmp.cleanup()
    def launch(self):
        p=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",self.tmp.name,"--dagu",DAGU],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.children.append(p)
        return p
    def wait_submitted(self,p):
        end=time.monotonic()+12
        while time.monotonic()<end:
            s=self.b.status(self.p,self.j,self.r)
            if s["integration"]["phase"]=="submitted":return s
            if p.poll() is not None:break
            time.sleep(.02)
        self.fail("no linked provider submission: "+str(self.l.state(self.r)))
    def assert_lease(self,state,run=None):
        run=run or self.r
        with self.l.connection() as db:
            lease=db.execute("SELECT state FROM leases WHERE task=?",(task_id(run),)).fetchone()
            self.assertEqual(lease[0],state)
    def assert_success(self,run=None):
        run=run or self.r
        s=self.l.state(run)
        self.assertEqual(s["state"],"succeeded",s)
        l=s["integration"]
        self.assertEqual(l["phase"],"completed")
        self.assertEqual(l["task_id"],task_id(run))
        self.assertEqual(l["provider_task_id"],l["task_id"])
        self.assertEqual(l["release_state"],"released")
        self.assertEqual(s["nodes"][-1]["output"]["artifact"]["task_id"],l["task_id"])
        self.assertEqual(s["nodes"][-1]["output"]["sha256"],digest(s["nodes"][-1]["output"]["artifact"]))
        self.assertEqual(s["nodes"][0]["attempts"],1)
        kinds=[e["kind"] for e in s["events"]]
        for kind in ("policy_fixture_qualified","resource_reserved","synthetic_provider_submitted","agent_turn_linked","resource_released","agent_artifact_verified"):
            self.assertEqual(kinds.count(kind),1,kind)
        self.assertEqual([e["seq"] for e in s["events"]],list(range(1,s["last_event_sequence"]+1)))
        self.assertEqual(len(set(e["payload"]["agent_seq"] for e in s["events"] if e["kind"]=="agent_observation")),l["provider_cursor"])
        self.assert_lease("released",run)
        with self.l.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM synthetic_tasks WHERE run_id=?",(run,)).fetchone()[0],1)
        return s
    def test_end_to_end_idempotency_retry_and_reuse(self):
        self.assertEqual(self.b.submit(self.p,self.j,self.req)["run_id"],self.r)
        with self.assertRaises((ValueError,PermissionError)):
            self.b.submit(self.p,self.j,dict(self.req,inputs={"goal":"different"}))
        with self.assertRaises(PermissionError):self.b.status("other",self.j,self.r)
        self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
        s=self.assert_success()
        self.assertEqual(s["nodes"][1]["attempts"],2)
        self.assertEqual(len(self.b.artifacts(self.p,self.j,self.r)["items"]),6)
        page=self.b.events(self.p,self.j,self.r,0,2)
        next_page=self.b.events(self.p,self.j,self.r,page["next_cursor"],2)
        self.assertEqual([x["seq"] for x in page["items"]+next_page["items"]],[1,2,3,4])
        from integrations.mcp.pilot_backend import provision_fixture_grant
        req=dict(self.req,idempotency_key="second")
        provision_fixture_grant(self.tmp.name,self.token,req,time.time()+300)
        second=self.b.submit(self.p,self.j,req)["run_id"]
        self.assertEqual(Dispatcher(self.l,DAGU).run_next(),second)
        self.assert_success(second)
    def test_real_cancellation_releases_after_confirmed_terminal(self):
        p=self.launch(); self.wait_submitted(p)
        self.assert_lease("reserved")
        self.assertEqual(self.b.cancel(self.p,self.j,self.r)["state"],"cancel_requested")
        self.assertEqual(p.wait(timeout=20),0)
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"canceled",s)
        self.assertIn(s["integration"]["provider_state"],("cancelled","completed"))
        self.assertIsNone(s["nodes"][-1]["output"])
        self.assert_lease("released")
    def test_real_crash_after_a2_submission_recovers_one_task(self):
        p=self.launch(); self.wait_submitted(p)
        self.assert_lease("reserved")
        p.kill(); p.wait(timeout=5)
        self.assertIsNone(Dispatcher(Ledger(self.tmp.name),DAGU).run_next())
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"outcome_unknown")
        self.assertEqual(s["integration"]["release_state"],"reserved")
        time.sleep(.5)
        self.assertEqual(self.l.state(self.r)["last_event_sequence"],s["last_event_sequence"])
    def test_real_crash_with_cancel_request_reconciles_lease(self):
        p=self.launch(); self.wait_submitted(p)
        self.b.cancel(self.p,self.j,self.r)
        p.kill();p.wait(timeout=5)
        Dispatcher(Ledger(self.tmp.name),DAGU).run_next()
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"outcome_unknown",s)
        self.assert_lease("reserved")
    def test_lost_ack_holds_lease_no_replay(self):
        with self.l.tx() as db:db.execute("UPDATE integration_links SET fault='lost_ack' WHERE run_id=?",(self.r,))
        self.assertEqual(Dispatcher(self.l,DAGU).run_next(),self.r)
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"outcome_unknown",s)
        self.assertEqual(s["integration"]["phase"],"unknown")
        self.assert_lease("reserved")
        self.assertIsNone(Dispatcher(Ledger(self.tmp.name),DAGU).run_next())
        with self.l.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM synthetic_tasks").fetchone()[0],1)
        self.assertIsNone(self.l.state(self.r)["nodes"][-1]["output"])
    def test_policy_stop_denies_before_resource_and_agent(self):
        with self.l.tx() as db:db.execute("UPDATE integration_links SET stop_requested=1 WHERE run_id=?",(self.r,))
        Dispatcher(self.l,DAGU).run_next()
        s=self.l.state(self.r)
        self.assertEqual(s["state"],"failed",s)
        self.assertEqual(s["integration"]["phase"],"new")
        self.assertIsNone(s["integration"]["session_id"])
        self.assertIsNone(s["integration"]["release_state"])
        with self.l.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM synthetic_tasks").fetchone()[0],0)

if __name__=="__main__":unittest.main(verbosity=2)
