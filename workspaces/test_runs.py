import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch
import registry,bindings,plans,broker,scheduler,runs

def uid():return str(uuid.uuid4())

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.path=self.root/"fixture.sqlite"
        self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        self.pid=registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"One"}])["one"]
        self.dev=uid();self.token=uid()
        for kind,authority,ident in (("repository","github.com","fixture-repo"),("checkout",self.dev,"fixture-checkout"),("chat_conversation","account","chat-one")):
            bindings.confirm(self.db,self.pid,kind,authority,ident,evidence_ref="fixture")
        self.rev=plans.import_draft(self.db,self.pid,[{"id":"A06","title":"Recover","depends_on":[],"acceptance":"fixture","rollback":"hold"}],source_ref="fixture")
        plans.approve(self.db,self.pid,self.rev,approval_ref="fixture")
        plans.activate(self.db,self.pid,self.rev,expected_base=None)
        self.args={"expected_base":"a"*40,"desired_sha":"b"*40}
        self.receipt="c"*64
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def claim(self):
        self.scope=broker.Scope(self.pid,self.rev,"A06","fixture-repo","feature/fixture",self.dev,"fixture-checkout","github.commit_push",broker.arguments_digest(self.args))
        self.grant=broker.issue(self.db,self.scope,owner_approval_ref="fixture",now=100,ttl=120)
        self.req=uid()
        r=scheduler.claim(self.db,self.req,"account","chat-one",self.scope,self.grant,self.args,now=101,lease_seconds=60,enrolled_devices={self.dev})
        self.assertEqual(r["status"],"CLAIMED")
        self.run=r["run_id"];self.generation=r["generation"]
        return r
    def prepare(self):
        self.claim()
        self.assertTrue(runs.prepare_push(self.db,self.run,self.generation,self.scope,self.args,worker_token=self.token,now=102))
    def obs(self,sha=None,now=103,**changes):
        return replace(runs.Observation("fixture-repo","feature/fixture",sha or self.args["expected_base"],now),**changes)
    def begin(self,**kw):
        options={"worker_token":self.token,"now":103,"observation":self.obs(),"enrolled_devices":{self.dev}}
        options.update(kw)
        return runs.begin_push(self.db,self.run,self.generation,**options)
    def reconcile(self,**kw):
        options={"now":170,"observation":self.obs(self.args["desired_sha"],now=170),"worker_quiescent":True,"acceptance_digest":self.receipt,"accepted_sha":self.args["desired_sha"]}
        options.update(kw)
        return runs.reconcile_push(self.db,self.run,self.generation,**options)
    def test_durable_expectation_idempotent_and_exact(self):
        self.prepare()
        self.assertFalse(runs.prepare_push(self.db,self.run,self.generation,self.scope,self.args,worker_token=self.token,now=103))
        with self.assertRaises(ValueError):runs.prepare_push(self.db,self.run,self.generation,self.scope,dict(self.args,desired_sha="d"*40),worker_token=self.token,now=103)
        with self.assertRaises(ValueError):runs.prepare_push(self.db,self.run,self.generation,self.scope,self.args,worker_token=uid(),now=103)
        self.db.close();self.db=sqlite3.connect(self.path)
        self.assertTrue(self.begin()["permit"])
    def test_one_start_only(self):
        self.prepare()
        self.assertTrue(self.begin()["permit"])
        self.assertEqual(self.begin()["status"],"RECONCILIATION_REQUIRED")
        self.assertFalse(self.begin()["execution_dispatched"])
    def test_concurrent_start_one_permit(self):
        self.prepare()
        def call(_):
            db=sqlite3.connect(self.path)
            try:return runs.begin_push(db,self.run,self.generation,worker_token=self.token,now=103,observation=self.obs(),enrolled_devices={self.dev})["permit"]
            finally:db.close()
        with ThreadPoolExecutor(max_workers=4) as pool:self.assertEqual(sum(pool.map(call,range(8))),1)
    def test_stale_worker_and_heartbeat_renewal(self):
        self.prepare()
        self.assertEqual(self.begin(worker_token=uid())["status"],"STALE_WORKER")
        self.assertEqual(self.begin(now=133,observation=self.obs(now=133))["status"],"STALE_WORKER")
        self.assertTrue(runs.renew(self.db,self.run,self.generation,worker_token=self.token,now=125,lease_seconds=60))
        self.assertTrue(self.begin(now=140,observation=self.obs(now=140))["permit"])
        with self.assertRaises(ValueError):runs.renew(self.db,self.run,self.generation,worker_token=self.token,now=190,lease_seconds=60)
    def test_observation_identity_and_freshness(self):
        self.prepare()
        for observation in (self.obs(repository_id="wrong"),self.obs(branch="feature/other"),self.obs(now=80),self.obs(now=104),self.obs("d"*40)):
            self.assertEqual(self.begin(observation=observation)["status"],"TARGET_UNVERIFIED")
        self.assertTrue(self.begin()["permit"])
    def test_pause_and_device_gate(self):
        self.prepare()
        self.assertEqual(self.begin(enrolled_devices=set())["status"],"DEVICE_NOT_ENROLLED")
        scheduler.set_paused(self.db,self.pid,True)
        self.assertEqual(self.begin()["status"],"PROJECT_PAUSED")
        scheduler.set_paused(self.db,self.pid,False)
        self.assertTrue(self.begin()["permit"])
    def test_expired_grant_stops_new_effect(self):
        self.prepare()
        for now in (125,150,175,200):runs.renew(self.db,self.run,self.generation,worker_token=self.token,now=now,lease_seconds=60)
        self.assertEqual(self.begin(now=220,observation=self.obs(now=220))["status"],"GRANT_NOT_CURRENT")
    def test_no_completion_without_start_or_receipt(self):
        self.prepare()
        self.assertEqual(self.reconcile()["status"],"NOT_STARTED")
        with self.assertRaises(ValueError):scheduler.record_verified_completion(self.db,self.run,self.generation,evidence_digest=self.receipt,now=103)
        self.begin()
        self.assertEqual(self.reconcile(acceptance_digest=None)["status"],"ACCEPTANCE_MISSING")
        self.assertEqual(self.reconcile(accepted_sha="d"*40)["status"],"ACCEPTANCE_SHA_MISMATCH")
        self.assertEqual(self.reconcile(worker_quiescent=False)["status"],"WORKER_NOT_QUIESCENT")
        self.assertEqual(self.reconcile()["status"],"RECONCILED")
        self.assertEqual(self.reconcile()["status"],"ALREADY_RECONCILED")
    def test_ambiguity_or_base_never_retries(self):
        self.prepare();self.begin()
        for observation,reason in ((self.obs(now=170),"BASE_STILL_PRESENT"),(self.obs("d"*40,now=170),"TARGET_AMBIGUOUS"),(self.obs(self.args["desired_sha"],now=100),"TARGET_UNVERIFIED")):
            r=self.reconcile(observation=observation)
            self.assertEqual(r["status"],reason);self.assertFalse(r["retry_permitted"])
        self.assertEqual(self.begin()["status"],"RECONCILIATION_REQUIRED")
        self.assertEqual(self.db.execute("SELECT state FROM scheduler_runs").fetchone()[0],"claimed")
    def test_stale_generation_denied(self):
        self.prepare()
        with self.assertRaises(ValueError):runs.begin_push(self.db,self.run,99,worker_token=self.token,now=103,observation=self.obs(),enrolled_devices={self.dev})
    def test_v5_migration_rollback(self):
        d=sqlite3.connect(":memory:")
        try:
            registry.configure(d)
            with registry.transaction(d):
                for create in (registry._create_v1,registry._create_v2,registry._create_v3,registry._create_v4,registry._create_v5):create(d)
                d.execute("PRAGMA user_version=5")
            def fail(db):
                db.execute("ALTER TABLE scheduler_intents ADD COLUMN action TEXT")
                raise RuntimeError("fixture")
            with patch.object(registry,"_create_v6",fail):
                with self.assertRaises(RuntimeError):registry.migrate(d)
            self.assertEqual(d.execute("PRAGMA user_version").fetchone()[0],5)
            self.assertNotIn("action",[r[1] for r in d.execute("PRAGMA table_info(scheduler_intents)")])
            self.assertEqual(registry.migrate(d),registry.SCHEMA_VERSION)
        finally:d.close()
    def test_real_local_push_crash_before_receipt(self):
        # All Git operations are restricted to fresh temporary local repositories.
        # Isolate global/system config and prohibit network protocols.
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_ALLOW_PROTOCOL="file",GIT_TERMINAL_PROMPT="0")
        remote=self.root/"remote.git";checkout=self.root/"checkout"
        def git(*args,cwd=None):
            return subprocess.run(["git",*args],cwd=cwd,env=env,check=True,capture_output=True,text=True,timeout=15).stdout.strip()
        git("init","--bare",str(remote));git("init",str(checkout))
        git("config","user.name","Fixture",cwd=checkout);git("config","user.email","fixture@example.invalid",cwd=checkout)
        git("checkout","-b","feature/fixture",cwd=checkout)
        (checkout/"fixture.txt").write_text("base")
        git("add","fixture.txt",cwd=checkout);git("commit","-m","base",cwd=checkout)
        base=git("rev-parse","HEAD",cwd=checkout)
        git("push",str(remote),"HEAD:refs/heads/feature/fixture",cwd=checkout)
        (checkout/"fixture.txt").write_text("desired")
        git("add","fixture.txt",cwd=checkout);git("commit","-m","desired",cwd=checkout)
        desired=git("rev-parse","HEAD",cwd=checkout)
        self.args={"expected_base":base,"desired_sha":desired};self.prepare()
        self.assertTrue(self.begin()["permit"])
        # Child exits abruptly immediately after the real local push. It never
        # opens the ledger or persists a completion receipt.
        p=subprocess.run([sys.executable,"-c",
            "import os,subprocess,sys; subprocess.run(['git','-C',sys.argv[1],'push',sys.argv[2],'HEAD:refs/heads/feature/fixture'],check=True,capture_output=True); os._exit(77)",
            str(checkout),str(remote)],env=env,capture_output=True,timeout=15)
        self.assertEqual(p.returncode,77,p.stderr)
        self.db.close();self.db=sqlite3.connect(self.path);registry.migrate(self.db)
        self.assertEqual(self.db.execute("SELECT state FROM push_effects").fetchone()[0],"started")
        self.assertEqual(self.begin()["status"],"RECONCILIATION_REQUIRED")
        observed=git("--git-dir="+str(remote),"rev-parse","refs/heads/feature/fixture")
        self.assertEqual(observed,desired)
        payload=git("--git-dir="+str(remote),"show",desired+":fixture.txt")
        self.assertEqual(payload,"desired")
        evidence=hashlib.sha256(payload.encode()).hexdigest()
        result=self.reconcile(observation=self.obs(observed,now=170),acceptance_digest=evidence,accepted_sha=desired)
        self.assertEqual(result["status"],"RECONCILED");self.assertFalse(result["retry_permitted"])
        self.assertEqual(self.db.execute("SELECT state FROM scheduler_runs").fetchone()[0],"completed")
        self.assertEqual(self.db.execute("SELECT count(*) FROM scheduler_intents").fetchone()[0],1)
        self.assertEqual(git("--git-dir="+str(remote),"rev-list","--count","refs/heads/feature/fixture"),"2")
        print("LOCAL_GIT_CRASH_RECOVERY: actual push, child exit 77, SHA verified after reopen, no replay, two commits")

if __name__=="__main__":unittest.main()
