"""Genuine broker-issued grants and independent child revalidation; no inference."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import broker,registry,bindings,plans
from workspaces.native_grant import issue,NativeGrantAuthority

class NativeControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve();self.path=self.root/"workspaces.sqlite"
        fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_RDWR,0o600);os.close(fd)
        db=sqlite3.connect(self.path)
        try:
            registry.migrate(db)
            self.pid=registry.import_catalog(db,"fixture",[{"source_key":"one","display_name":"One"}])["one"]
            self.dev=str(uuid.uuid4())
            self.tasks=[{"id":"A04","title":"Native controller","depends_on":[],"acceptance":"fixture","rollback":"hold"}]
            self.rev=plans.import_draft(db,self.pid,self.tasks,source_ref="fixture")
            plans.approve(db,self.pid,self.rev,approval_ref="synthetic owner fixture")
            plans.activate(db,self.pid,self.rev,expected_base=None)
            bindings.confirm(db,self.pid,"repository","github.com","repo-fixture",evidence_ref="fixture")
            bindings.confirm(db,self.pid,"checkout",self.dev,"checkout-fixture",evidence_ref="fixture")
        finally:db.close()
        self.scope=broker.Scope(self.pid,self.rev,"A04","repo-fixture","feature/fixture",self.dev,"checkout-fixture",
            "planner.consult","0"*64,"codex",broker.MODELS["codex"],"high")
        self.context={"project":self.pid,"worker":"fixture-worker","provider":"codex","scope":"synthetic",
            "model":self.scope.model,"run_id":str(uuid.uuid4()),"session_id":str(uuid.uuid4()),
            "turn_id":str(uuid.uuid4()),"device_id":self.dev,"fence":uuid.uuid4().hex}
        self.task={"id":"native-"+self.context["turn_id"],"project":self.pid,"capability":"coding",
            "data_class":"synthetic","extra_spend_usd":0}
        self.request={"provider":"codex","model":self.scope.model,"scope":"synthetic","effort":"high",
                      "previous_task":None,"request_digest":"a"*64}
        self.gid,self.scope=issue(self.path,self.scope,self.task,self.context,self.request,
            owner_approval_ref="synthetic owner-side qualification only",enrolled_devices={self.dev})
        self.auth=NativeGrantAuthority(self.path,self.gid,self.scope,self.task,self.context,self.request,
                                        enrolled_devices=lambda:{self.dev})
    def tearDown(self):self.tmp.cleanup()
    def child(self,ctx):
        # All envelope values come from the trusted qualification parent,
        # never from a job's stdin in the production resolver.
        code="""import json,sys,broker
from pathlib import Path
from workspaces.native_grant import NativeGrantAuthority
x=json.loads(sys.stdin.read())
a=NativeGrantAuthority(Path(x['path']),x['grant'],broker.Scope(**x['scope']),x['task'],x['context'],x['request'],enrolled_devices=lambda:{x['scope']['device_id']})
print(json.dumps(a('native_dispatch',x['check'])))
"""
        x={"path":str(self.path),"grant":self.gid,"scope":asdict(self.scope),"task":self.task,
           "context":self.context,"request":self.request,"check":ctx}
        p=subprocess.run([sys.executable,"-c",code],input=json.dumps(x),text=True,capture_output=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr)
        return json.loads(p.stdout)
    def test_cross_process_grant_and_revocation(self):
        exact={**self.context,"request":self.request}
        self.assertTrue(self.child(exact))
        self.assertFalse(self.child({**exact,"fence":"0"*32}))
        db=sqlite3.connect(self.path)
        try:self.assertTrue(broker.revoke(db,self.gid,now=time.time()))
        finally:db.close()
        self.assertFalse(self.child(exact))
    def test_wrong_request_enrollment_and_settlement_denied(self):
        exact={**self.context,"request":self.request}
        self.assertTrue(self.auth("native_dispatch",exact))
        self.assertFalse(self.auth("native_dispatch",{**exact,"request":{**self.request,"request_digest":"b"*64}}))
        self.assertFalse(self.auth("native_settle",self.context))
        self.auth.devices=lambda:set()
        self.assertFalse(self.auth("native_dispatch",exact))
    def test_expiry_and_stale_plan(self):
        exact={**self.context,"request":self.request}
        db=sqlite3.connect(self.path)
        try:
            new=plans.import_draft(db,self.pid,[dict(self.tasks[0],acceptance="changed")],source_ref="fixture",parent_digest=self.rev)
            plans.approve(db,self.pid,new,approval_ref="fixture");plans.activate(db,self.pid,new,expected_base=self.rev)
        finally:db.close()
        self.assertFalse(self.child(exact))
    def test_actual_a6_claim_with_persisted_grant(self):
        from dashboard.resource_admission import SharedAdmission
        from dashboard.resource_final_admission import NativeGate
        from dashboard.resource_intelligence import VERSION
        now=time.time()
        registry_data={"schema_version":VERSION,
            "workers":[{"id":self.context["worker"],"authorized":True,"available":True,
                "observed_at":now,"capabilities":["coding"],"data_classes":["synthetic"],
                "disk_free_bytes":100*1024**3,"memory_free_percent":90,"cpu_busy_percent":5}],
            "providers":[{"id":"codex","authorized":True,"auth_mode":"subscription",
                "observed_at":now,"billing_observed_at":now,"extra_billing_disabled":True,
                "quota_pool_id":"codex","capabilities":["coding"],"data_classes":["synthetic"]}],
            "approvals":[{"approved":True,"project":self.pid,"worker":self.context["worker"],
                "provider":"codex","capability":"coding","data_class":"synthetic",
                "expires_at":now+60,"extra_spend_usd":0}]}
        usage={"schema_version":"usage.v1","auth_mode":"chatgpt","plan":"plus",
            "credit_state":{"hasCredits":False,"unlimited":False},"observations":[
                {"provider":"codex","scope":"account","source":"codex_app_server",
                 "quota_pool_id":"codex","metric":"used_percent","unit":"percent",
                 "evidence":"quota","observed_at":now,"window_minutes":m,
                 "window_end":now+600,"value":5} for m in (300,10080)]}
        # Synthetic account facts only; real broker authority and real A6 DB.
        shared=SharedAdmission(self.root/"a6.sqlite",lambda:registry_data,lambda:usage,self.auth)
        gate=NativeGate(shared,self.task,self.context,self.request,self.auth,
                        lambda provider:provider=="codex",lambda _:False)
        self.assertTrue(gate(self.request))
        tid=str(uuid.uuid4())
        self.assertFalse(gate.claim("provider",self.request,tid))
        self.assertTrue(gate.claim("launch",self.request,tid))
        self.assertFalse(gate.claim("launch",self.request,tid))
        self.assertTrue(self.child({**self.context,"request":self.request}))
        db=sqlite3.connect(self.path)
        try:self.assertTrue(broker.revoke(db,self.gid,now=time.time()))
        finally:db.close()
        self.assertFalse(gate.claim("worker",self.request,tid))
        self.assertFalse(gate.claim("provider",self.request,tid))
        self.assertEqual(len(shared.active()),1)
    def test_private_db_boundary(self):
        self.path.chmod(0o644)
        self.assertFalse(self.auth("native_dispatch",{**self.context,"request":self.request}))
if __name__=="__main__":unittest.main()
