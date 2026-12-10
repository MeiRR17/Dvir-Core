import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from dataclasses import replace
import registry,bindings,plans,broker,scheduler

def uid():return str(uuid.uuid4())
def task(i,deps=()):
    return {"id":i,"title":i,"depends_on":list(deps),"acceptance":"fixture","rollback":"hold"}

class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        self.args={"operation":"fixture"}
        self.a,self.b=self.project("a"),self.project("b")
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def project(self,name):
        p=registry.import_catalog(self.db,"fixture",[{"source_key":name,"display_name":name}])[name]
        device=uid()
        for kind,authority,ident in (("repository","github.com","repo-"+name),("checkout",device,"checkout-"+name),("chat_conversation","account","chat-"+name)):
            bindings.confirm(self.db,p,kind,authority,ident,evidence_ref="fixture")
        rev=plans.import_draft(self.db,p,[task("A"),task("B",["A"])],source_ref="fixture")
        plans.approve(self.db,p,rev,approval_ref="fixture")
        plans.activate(self.db,p,rev,expected_base=None)
        return broker.Scope(p,rev,"A","repo-"+name,"feature/fixture",device,"checkout-"+name,"project.test",broker.arguments_digest(self.args))
    def grant(self,s):
        return broker.issue(self.db,s,owner_approval_ref="fixture",now=100,ttl=1000)
    def claim(self,s,g,r=None,*,db=None,now=101,chat=None):
        return scheduler.claim(db or self.db,r or uid(),"account",chat or ("chat-"+s.repository_id.removeprefix("repo-")),s,g,self.args,now=now,lease_seconds=60,enrolled_devices={s.device_id})
    def finish(self,r,now=102):
        return scheduler.record_verified_completion(self.db,r["run_id"],r["generation"],evidence_digest="a"*64,now=now)
    def count(self,table):
        return self.db.execute("SELECT count(*) FROM "+table).fetchone()[0]
    def test_race_two_requests_one_claim_and_intent(self):
        grants=[self.grant(self.a),self.grant(self.a)]
        def call(g):
            db=sqlite3.connect(self.path)
            try:return self.claim(self.a,g,db=db)
            finally:db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(call,grants))
        self.assertEqual(sorted(r["status"] for r in results),["CLAIMED","PROJECT_BUSY"])
        self.assertEqual((self.count("scheduler_runs"),self.count("scheduler_intents"),self.count("scheduler_requests")),(1,1,2))
        self.assertEqual(self.db.execute("SELECT count(*) FROM effect_grants WHERE state='consumed'").fetchone()[0],1)
        self.assertTrue(all(not r["execution_dispatched"] for r in results))
    def test_replay_after_completion_does_not_advance(self):
        g=self.grant(self.a);key=uid();r=self.claim(self.a,g,key)
        self.assertTrue(self.finish(r))
        self.db.close();self.db=sqlite3.connect(self.path)
        replay=self.claim(self.a,g,key)
        self.assertTrue(replay["replay"]);self.assertEqual(replay["run_id"],r["run_id"])
        self.assertEqual(replay["run_state"],"completed")
        self.assertEqual(self.count("scheduler_intents"),1)
        nxt=replace(self.a,task_id="B");n=self.claim(nxt,self.grant(nxt))
        self.assertEqual(n["status"],"CLAIMED");self.assertEqual(n["generation"],2)
    def test_independent_project_remains_routable(self):
        a=self.claim(self.a,self.grant(self.a));b=self.claim(self.b,self.grant(self.b))
        self.assertEqual((a["status"],b["status"]),("CLAIMED","CLAIMED"))
        self.assertNotEqual(a["run_id"],b["run_id"])
    def test_dependency_order_and_no_consumption(self):
        s=replace(self.a,task_id="B");g=self.grant(s)
        self.assertEqual(self.claim(s,g)["status"],"NEXT_TASK_MISMATCH")
        self.assertEqual(self.count("scheduler_intents"),0)
        self.assertEqual(self.db.execute("SELECT state FROM effect_grants WHERE grant_id=?",(g,)).fetchone()[0],"active")
    def test_wrong_conversation_and_request_conflict(self):
        g=self.grant(self.a);key=uid()
        self.assertEqual(self.claim(self.a,g,key,chat="chat-b")["status"],"UNBOUND_CONVERSATION")
        self.assertEqual(self.count("scheduler_requests"),0)
        self.claim(self.a,g,key)
        self.assertEqual(self.claim(self.b,self.grant(self.b),key)["status"],"REQUEST_ID_CONFLICT")
    def test_pause_requires_new_request(self):
        scheduler.set_paused(self.db,self.a.project_id,True)
        g=self.grant(self.a);key=uid()
        self.assertEqual(self.claim(self.a,g,key)["status"],"PROJECT_PAUSED")
        scheduler.set_paused(self.db,self.a.project_id,False)
        self.assertEqual(self.claim(self.a,g,key)["status"],"PROJECT_PAUSED")
        self.assertEqual(self.claim(self.a,g)["status"],"CLAIMED")
    def test_expiry_never_steals_claim(self):
        r=self.claim(self.a,self.grant(self.a))
        g=self.grant(self.a)
        self.assertEqual(self.claim(self.a,g,now=161)["status"],"RECONCILIATION_REQUIRED")
        with self.assertRaises(ValueError):self.finish(r,now=161)
        self.assertEqual(self.count("scheduler_intents"),1)
    def test_approval_consumption_rolls_back_with_intent(self):
        g=self.grant(self.a)
        self.db.execute("CREATE TRIGGER fixture_failure BEFORE INSERT ON scheduler_intents BEGIN SELECT RAISE(ABORT,'fixture'); END")
        self.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):self.claim(self.a,g)
        self.assertEqual(self.db.execute("SELECT state FROM effect_grants WHERE grant_id=?",(g,)).fetchone()[0],"active")
        self.assertEqual((self.count("scheduler_runs"),self.count("scheduler_requests"),self.count("scheduler_intents")),(0,0,0))
        self.db.execute("DROP TRIGGER fixture_failure");self.db.commit()
        self.assertEqual(self.claim(self.a,g)["status"],"CLAIMED")
    def test_revision_change_blocked_while_claimed(self):
        r=self.claim(self.a,self.grant(self.a))
        p=self.a.project_id;old=self.a.plan_digest
        new=plans.import_draft(self.db,p,[task("C")],source_ref="fixture",parent_digest=old)
        plans.approve(self.db,p,new,approval_ref="fixture")
        with self.assertRaises(ValueError):plans.activate(self.db,p,new,expected_base=old)
        self.finish(r)
        self.assertTrue(plans.activate(self.db,p,new,expected_base=old))
        self.assertEqual(self.claim(self.a,uid())["status"],"STALE_REVISION")
    def test_receipt_fencing_and_plan_complete(self):
        r=self.claim(self.a,self.grant(self.a))
        with self.assertRaises(ValueError):scheduler.record_verified_completion(self.db,r["run_id"],99,evidence_digest="a"*64,now=102)
        self.assertTrue(self.finish(r));self.assertFalse(self.finish(r))
        s=replace(self.a,task_id="B");b=self.claim(s,self.grant(s))
        self.assertTrue(self.finish(b))
        self.assertEqual(self.claim(s,self.grant(s))["status"],"PLAN_COMPLETE")
    def test_wrong_grant_does_not_create_intent(self):
        g=self.grant(replace(self.a,branch="feature/other"))
        self.assertEqual(self.claim(self.a,g)["status"],"SCOPE_MISMATCH")
        self.assertEqual(self.count("scheduler_intents"),0)
    def test_v4_migration_rollback(self):
        db=sqlite3.connect(":memory:")
        try:
            registry.configure(db)
            with registry.transaction(db):
                for create in (registry._create_v1,registry._create_v2,registry._create_v3,registry._create_v4):create(db)
                db.execute("PRAGMA user_version=4")
            def fail(conn):
                conn.execute("CREATE TABLE scheduler_runs(x)")
                raise RuntimeError("fixture")
            with patch.object(registry,"_create_v5",fail):
                with self.assertRaises(RuntimeError):registry.migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],4)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='scheduler_runs'").fetchone())
            self.assertEqual(registry.migrate(db),registry.SCHEMA_VERSION)
        finally:db.close()

if __name__=="__main__":unittest.main()
