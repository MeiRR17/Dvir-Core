import os
import tempfile
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from dashboard.resource_admission import SharedAdmission,ResourceRuntime,AdmissionDenied,key,FIXTURE_DIGEST
from dashboard.resource_intelligence import VERSION
from gateway.test_a2_runtime_adapter import Fixture
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.contract import digest
from workflows.runtime import Dispatcher
from integrations.mcp.pilot_backend import PilotBackend, provision_fixture_grant

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.now=time.time()
        self.worker={"id":"w","authorized":True,"available":True,"observed_at":self.now,
                     "cpu_busy_percent":10,"memory_free_percent":70,"disk_free_bytes":100*1024**3,
                     "capabilities":["coding","fixture"],"data_classes":["synthetic"]}
        self.provider={"id":"codex","authorized":True,"auth_mode":"subscription","observed_at":self.now,
                       "billing_observed_at":self.now,"extra_billing_disabled":True,"quota_pool_id":"codex",
                       "capabilities":["coding"],"data_classes":["synthetic"]}
        self.approval={"approved":True,"project":"fixture","worker":"w","provider":"codex","capability":"coding",
                       "data_class":"synthetic","expires_at":self.now+600,"extra_spend_usd":0}
        self.registry={"schema_version":VERSION,"workers":[self.worker],"providers":[self.provider],"approvals":[self.approval]}
        self.usage={"schema_version":"usage.v1","auth_mode":"chatgpt","plan":"plus","credit_state":{"hasCredits":False,"unlimited":False},
                    "observations":[{"provider":"codex","scope":"account","source":"codex_app_server","quota_pool_id":"codex",
                     "metric":"used_percent","unit":"percent","evidence":"quota","observed_at":self.now,
                     "window_minutes":m,"window_end":self.now+600,"value":5} for m in (300,10080)]}
        self.allowed=True
        self.proved=False
        self.ledger=Ledger(self.root/"shared")
        self.gate=SharedAdmission(self.ledger.path,lambda:self.registry,lambda:self.usage,lambda op,ctx:self.allowed)
        self.backend=Fixture()
        self.a=self.runtime()
        self.sid=self.a.create_session("codex")
        self.other=self.a.create_session("codex")
    def tearDown(self):self.tmp.cleanup()
    def runtime(self):
        return ResourceRuntime(self.root/"a2",self.backend,self.gate,"fixture","w",lambda ctx:self.proved)
    def start(self,sid=None):
        return self.a.start_turn(sid or self.sid,"synthetic","test","one")
    def test_concurrent_two_turns_one_launch(self):
        def launch(s):
            try:return self.start(s)["status"]
            except AdmissionDenied:return "blocked"
        with ThreadPoolExecutor(max_workers=2) as ex:
            results=list(ex.map(launch,[self.sid,self.other]))
        self.assertEqual(sorted(results),["blocked","submitted"])
        self.assertEqual(len(self.backend.calls),1)
        self.assertEqual(len(self.gate.active()),1)
    def test_cancel_and_verified_release_after_restart(self):
        t=self.start();self.a.cancel(self.sid)
        self.assertEqual(self.a.status(self.sid)["turn"]["status"],"cancel_requested")
        self.assertEqual(len(self.gate.active()),1)
        self.backend.records[t["task"]]["status"]="cancelled"
        self.a=self.runtime()
        self.assertEqual(self.a.status(self.sid)["turn"]["status"],"cancelled")
        self.assertEqual(len(self.gate.active()),1)
        self.proved=True
        self.a.status(self.sid)
        self.assertEqual(self.gate.active(),[])
        self.start(self.other)
        self.assertEqual(len(self.backend.calls),2)
    def test_ambiguous_submit_remains_reserved(self):
        self.backend.fail=True
        with self.assertRaises(TimeoutError):self.start()
        self.a=self.runtime()
        self.assertEqual(self.start()["status"],"outcome_unknown")
        self.proved=True
        self.a.status(self.sid)
        self.assertEqual(len(self.gate.active()),1)
        with self.assertRaises(AdmissionDenied):self.start(self.other)
    def test_stale_native_and_billing_and_auth(self):
        self.usage["observations"][0]["observed_at"]-=61
        with self.assertRaises(AdmissionDenied):self.start()
        self.usage["observations"][0]["observed_at"]=time.time()
        self.provider["extra_billing_disabled"]=None
        with self.assertRaises(AdmissionDenied):self.start()
        self.provider["extra_billing_disabled"]=True
        self.allowed=False
        with self.assertRaises(AdmissionDenied):self.start()
        self.assertEqual(self.backend.calls,[])
        self.assertEqual(self.gate.active(),[])
    def canonical_run(self):
        # Real A4 grant, real integrated submission and the SAME ledger/lease
        # used by the synthetic A2 resource test. No legacy wrapper or bypass.
        import secrets
        token=secrets.token_hex(32)
        req={"workflow_id":"P01-fixture","workflow_version":fixture()["version"],
             "definition_digest":digest(fixture()),"input_digest":digest({"goal":"Synthetic"}),
             "idempotency_key":"one","inputs":{"goal":"Synthetic"}}
        provision_fixture_grant(self.ledger.root,token,req,time.time()+300)
        backend=PilotBackend(self.ledger.root,token)
        run=backend.submit("fixture-owner","fixture",req)["run_id"]
        return self.ledger,run,backend
    def test_a8_shares_slot_and_real_exit(self):
        from unittest.mock import patch
        ledger,run,_=self.canonical_run()
        d=Dispatcher(ledger,"/usr/bin/true")
        t=self.start()
        with patch("workflows.runtime.subprocess.Popen") as launch:
            self.assertIsNone(d.run_next())
            launch.assert_not_called()
        self.assertEqual(ledger.state(run)["state"],"queued")
        self.backend.records[t["task"]]["status"]="completed"
        self.proved=True
        self.a.status(self.sid)
        self.assertEqual(d.run_next(),run)
        state=ledger.state(run)
        self.assertEqual(state["state"],"failed") # true is not Dagu completion
        self.assertEqual(state["integration"]["resource_contract"],"a6-canonical-v1")
        self.assertEqual(state["integration"]["release_state"],"released")
        self.assertEqual(state["events"][-1]["payload"]["engine_exit"],0)
        self.assertEqual(self.gate.active(),[])
    def test_fixture_crash_hold_and_explicit_reconciliation(self):
        ctx={"project":"fixture","worker":"w","definition_digest":FIXTURE_DIGEST}
        self.gate.reserve_fixture("a8:crash",ctx)
        reopened=SharedAdmission(self.gate.path,lambda:self.registry,lambda:self.usage,lambda *a:True)
        with self.assertRaises(AdmissionDenied):self.start()
        self.assertFalse(reopened.settle("a8:crash",{},lambda _:False))
        self.assertEqual(len(reopened.active()),1)
        self.assertTrue(reopened.settle("a8:crash",{},lambda _:True))
        self.start()
    @unittest.skipUnless(Path(os.environ.get("DVIR_TEST_DAGU","/opt/homebrew/bin/dagu")).is_file(),"Dagu unavailable")
    def test_real_dagu_cancel_keeps_slot_until_exit(self):
        ledger,run,backend=self.canonical_run()
        d=Dispatcher(ledger,os.environ.get("DVIR_TEST_DAGU","/opt/homebrew/bin/dagu"))
        with ThreadPoolExecutor(max_workers=1) as ex:
            future=ex.submit(d.run_next)
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                if ledger.state(run)["nodes"][1]["state"]=="retry_pending":break
                if future.done():self.fail("fixture exited before cancellation test")
                time.sleep(.02)
            else:self.fail("no observed Dagu retry")
            self.assertEqual(len(self.gate.active()),1)
            with self.assertRaises(AdmissionDenied):self.start()
            self.assertEqual(backend.cancel("fixture-owner","fixture",run)["state"],"cancel_requested")
            self.assertEqual(future.result(timeout=20),run)
        state=ledger.state(run)
        self.assertEqual(state["state"],"canceled")
        self.assertEqual(state["integration"]["resource_contract"],"a6-canonical-v1")
        self.assertEqual(state["integration"]["release_state"],"released")
        self.assertEqual(self.gate.active(),[])
        self.start()
        self.assertEqual(len(self.backend.calls),1)
    def test_view(self):
        self.assertEqual(self.gate.view()["reserved_jobs"],0)
        self.start()
        v=self.gate.view()
        self.assertEqual(v["reserved_jobs"],1)
        self.assertNotIn("lease",v)

if __name__=="__main__":unittest.main()
