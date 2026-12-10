import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch
import registry
import bindings
import plans
import broker
import planner_router

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        self.pid=registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"One"}])["one"]
        self.dev=str(uuid.uuid4())
        self.tasks=[{"id":"A04","title":"Broker","depends_on":[],"acceptance":"fixture","rollback":"hold"}]
        self.rev=plans.import_draft(self.db,self.pid,self.tasks,source_ref="fixture")
        plans.approve(self.db,self.pid,self.rev,approval_ref="fixture")
        plans.activate(self.db,self.pid,self.rev,expected_base=None)
        bindings.confirm(self.db,self.pid,"repository","github.com","repo-fixture",evidence_ref="fixture")
        bindings.confirm(self.db,self.pid,"checkout",self.dev,"checkout-fixture",evidence_ref="fixture")
        self.args={"fixture":"DO-NOT-LOG-TEST-SECRET"}
        self.scope=broker.Scope(self.pid,self.rev,"A04","repo-fixture","feature/fixture",self.dev,"checkout-fixture","project.test",broker.arguments_digest(self.args))
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def issue(self,s=None):
        return broker.issue(self.db,s or self.scope,owner_approval_ref="DO-NOT-LOG-APPROVAL-SECRET",now=100,ttl=60)
    def check(self,g,s=None,**kw):
        vals={"now":105,"enrolled_devices":{self.dev}}
        vals.update(kw)
        return broker.authorize_once(self.db,g,s or self.scope,self.args,**vals)
    def quota(self,**kw):
        v={"source":"native app-server","checked_at":104,"auth":"chatgpt","plan":"plus","credits_present":False,"ordinary_usage_allowed":True,"quota_exhausted":False,"used_percent":[10,20]}
        v.update(kw);return v
    def planner(self,provider="codex"):
        return replace(self.scope,action="planner.consult",provider=provider,model=broker.MODELS[provider],effort="high")
    def gateway(self,q):
        return {"gateway_evidence":{"quota":q,"codex_billing":True,"claude_billing":True},"router_select":planner_router.select}
    def test_one_shot_never_dispatches(self):
        g=self.issue()
        self.assertEqual(self.check(g),{"authorized":True,"reason":"EXACT_SCOPE_CONSUMED","execution_dispatched":False})
        self.assertEqual(self.check(g)["reason"],"GRANT_INACTIVE")
    def test_wrong_branch_and_action_denied(self):
        g=self.issue()
        for s in (replace(self.scope,branch="feature/other"),replace(self.scope,action="project.edit")):
            self.assertEqual(self.check(g,s)["reason"],"SCOPE_MISMATCH")
        for branch in ("main","master","refs/heads/main","feature/../other"):
            self.assertEqual(self.check(g,replace(self.scope,branch=branch))["reason"],"INVALID_SCOPE_OR_ARGUMENTS")
        self.assertTrue(self.check(g)["authorized"])
    def test_wrong_arguments_denied(self):
        g=self.issue()
        result=broker.authorize_once(self.db,g,self.scope,{"fixture":"different"},now=105,enrolled_devices={self.dev})
        self.assertEqual(result["reason"],"INVALID_SCOPE_OR_ARGUMENTS")
        self.assertTrue(self.check(g)["authorized"])
    def test_expired_future_and_revoked(self):
        g=self.issue()
        self.assertEqual(self.check(g,now=99)["reason"],"GRANT_EXPIRED_OR_NOT_YET_VALID")
        self.assertEqual(self.check(g,now=160)["reason"],"GRANT_EXPIRED_OR_NOT_YET_VALID")
        self.assertTrue(broker.revoke(self.db,g,now=106))
        self.assertEqual(self.check(g,now=107)["reason"],"GRANT_INACTIVE")
    def test_device_enrollment_and_exact_binding(self):
        g=self.issue()
        self.assertEqual(self.check(g,enrolled_devices=set())["reason"],"DEVICE_NOT_ENROLLED")
        self.assertEqual(self.check(g,replace(self.scope,device_id=str(uuid.uuid4())))["reason"],"SCOPE_MISMATCH")
        with self.assertRaises(ValueError):self.issue(replace(self.scope,checkout_id="unconfirmed"))
        with self.assertRaises(ValueError):self.issue(replace(self.scope,repository_id="unconfirmed"))
    def test_stale_revision_invalidates_grant(self):
        g=self.issue()
        new=plans.import_draft(self.db,self.pid,[dict(self.tasks[0],acceptance="changed")],source_ref="fixture",parent_digest=self.rev)
        plans.approve(self.db,self.pid,new,approval_ref="fixture")
        plans.activate(self.db,self.pid,new,expected_base=self.rev)
        self.assertEqual(self.check(g)["reason"],"STALE_REVISION")
    def test_planner_stale_paid_and_unknown_denied(self):
        s=self.planner();g=self.issue(s)
        self.assertEqual(self.check(g,s)["reason"],"GATEWAY_EVIDENCE_UNAVAILABLE")
        for q in (self.quota(checked_at=40),self.quota(credits_present=True),self.quota(auth="api"),self.quota(used_percent=[95,20],quota_exhausted=True),self.quota(ordinary_usage_allowed=None)):
            self.assertEqual(self.check(g,s,**self.gateway(q))["reason"],"GATEWAY_ROUTE_DENIED")
        ev=self.gateway(self.quota());ev["gateway_evidence"]["codex_billing"]=False
        self.assertEqual(self.check(g,s,**ev)["reason"],"GATEWAY_ROUTE_DENIED")
        self.assertTrue(self.check(g,s,**self.gateway(self.quota()))["authorized"])
    def test_opus_only_confirmed_exhaustion(self):
        s=self.planner("claude");g=self.issue(s)
        self.assertFalse(self.check(g,s,**self.gateway(self.quota()))["authorized"])
        self.assertFalse(self.check(g,s,**self.gateway(self.quota(used_percent=[95,20],quota_exhausted=True)))["authorized"])
        q=self.quota(used_percent=[100,20],quota_exhausted=True,ordinary_usage_allowed=False)
        ev=self.gateway(q);ev["gateway_evidence"]["claude_billing"]=False
        self.assertFalse(self.check(g,s,**ev)["authorized"])
        self.assertTrue(self.check(g,s,**self.gateway(q))["authorized"])
    def test_wrong_planner_model_or_effort(self):
        for s in (replace(self.planner(),effort="xhigh"),replace(self.planner(),model="other")):
            with self.assertRaises(ValueError):self.issue(s)
    def test_audit_contains_no_argument_or_approval_secret(self):
        g=self.issue();self.check(g)
        dump="\n".join(self.db.iterdump())
        self.assertNotIn("DO-NOT-LOG-TEST-SECRET",dump)
        self.assertNotIn("DO-NOT-LOG-APPROVAL-SECRET",dump)
        self.assertEqual(self.db.execute("SELECT decision,reason FROM admission_events ORDER BY event_id").fetchall(),[("issue","EXACT_SCOPE_RECORDED"),("allow","EXACT_SCOPE_CONSUMED")])
    def test_concurrent_consumption_one_winner(self):
        g=self.issue()
        def run(_):
            db=sqlite3.connect(self.path)
            try:return broker.authorize_once(db,g,self.scope,self.args,now=105,enrolled_devices={self.dev})["authorized"]
            finally:db.close()
        with ThreadPoolExecutor(max_workers=4) as pool:self.assertEqual(sum(pool.map(run,range(8))),1)
    def test_v3_migration_rollback(self):
        db=sqlite3.connect(":memory:")
        try:
            registry.configure(db)
            with registry.transaction(db):
                registry._create_v1(db);registry._create_v2(db);registry._create_v3(db)
                db.execute("PRAGMA user_version=3")
            def fail(conn):
                conn.execute("CREATE TABLE effect_grants (x TEXT)")
                raise RuntimeError("fixture interruption")
            with patch.object(registry,"_create_v4",fail):
                with self.assertRaises(RuntimeError):registry.migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],3)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='effect_grants'").fetchone())
            self.assertEqual(registry.migrate(db),registry.SCHEMA_VERSION)
        finally:db.close()

if __name__=="__main__":unittest.main()
