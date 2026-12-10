import json
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import registry,bindings,plans,broker,scheduler
import browser_handoff as h
import workspace_catalog_host as host

ORIGIN="chrome-extension://"+"a"*32+"/"
OTHER="chrome-extension://"+"b"*32+"/"
FOLDER="g-p-12345678"
URL="https://chatgpt.com/g/"+FOLDER
CHAT=URL+"/c/fixture-chat"
def uid():return str(uuid.uuid4())

class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.db=sqlite3.connect(self.path);registry.migrate(self.db)
        ids=registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"Same"},{"source_key":"two","display_name":"Same"}])
        self.p,self.other=ids["one"],ids["two"]
        bindings.confirm(self.db,self.p,"chat_project","account",FOLDER,evidence_ref="fixture")
        self.raw=json.dumps({"version":1,"observedAt":100,"projects":[{"id":FOLDER,"url":URL+"/project","openTabs":1}]}).encode()
        self.catalog=h.parse_catalog(self.raw,origin=ORIGIN,account_scope="account",now=101)
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def obs(self,url=CHAT,now=103,**kw):
        return replace(h.Observation(ORIGIN,"account",url,now),**kw)
    def bind(self,**kw):
        opts={"origin":ORIGIN,"account_scope":"account","observation":self.obs(),"catalog":self.catalog,"owner_evidence_ref":"fixture:owner","now":103}
        opts.update(kw)
        return h.confirm_manual_conversation(self.db,self.p,**opts)
    def prep(self,request=None,**kw):
        opts={"origin":ORIGIN,"account_scope":"account","url":URL+"/project","catalog":self.catalog,"now":102}
        opts.update(kw);request=request or uid()
        return request,h.prepare(self.db,request,self.p,**opts)
    def verify(self,request,**kw):
        opts={"observation":self.obs(URL+"/project"),"catalog":self.catalog,"now":104}
        opts.update(kw)
        return h.verify(self.db,request,**opts)
    def test_exact_urls_and_lookalikes(self):
        self.assertEqual(h.destination(URL),(FOLDER,None,URL+"/project"))
        self.assertEqual(h.destination(CHAT),(FOLDER,"fixture-chat",CHAT))
        for u in ("https://chatgpt.com.evil/g/"+FOLDER,"https://chatgpt.com@evil.example/g/"+FOLDER,"http://chatgpt.com/g/"+FOLDER,"https://chatgpt.com:443/g/"+FOLDER,URL+"/project?next=x",URL+"/project#x",URL+"/c/a%2fb","https://chatgpt.com/c/fixture-chat",URL+"/../project"):
            with self.assertRaises(ValueError):h.destination(u)
    def test_catalog_freshness_size_duplicate_and_identity(self):
        for raw,now in ((self.raw,221),(self.raw,99),(b"x"*(h.MAX_CATALOG_BYTES+1),101),(b'{"version":1,"version":1}',101)):
            with self.assertRaises(ValueError):h.parse_catalog(raw,origin=ORIGIN,account_scope="account",now=now)
        doc=json.loads(self.raw);doc["projects"]*=2
        with self.assertRaises(ValueError):h.parse_catalog(json.dumps(doc).encode(),origin=ORIGIN,account_scope="account",now=101)
        doc["projects"].pop();doc["projects"][0]["id"]="g-p-87654321"
        with self.assertRaises(ValueError):h.parse_catalog(json.dumps(doc).encode(),origin=ORIGIN,account_scope="account",now=101)
    def test_actual_legacy_host_catalog_format(self):
        root=self.root if hasattr(self,"root") else Path(self.tmp.name)/"catalog"
        rows=host.clean({"type":"publishCatalog","projects":[{"id":FOLDER,"url":URL+"/project","label":"fixture","repository":"owner/repo","openTabs":2}]})
        host.publish(rows,root)
        raw=(root/"catalog.json").read_bytes();ts=json.loads(raw)["observedAt"]
        c=h.parse_catalog(raw,origin=ORIGIN,account_scope="account",now=ts)
        self.assertEqual(c.folders,frozenset({FOLDER}))
        self.assertFalse(hasattr(c,"repository"))
    def test_manual_binding_enables_subsequent_owner_turn(self):
        self.assertTrue(self.bind());self.assertFalse(self.bind())
        rev=plans.import_draft(self.db,self.p,[{"id":"A07","title":"fixture","depends_on":[],"acceptance":"fixture","rollback":"hold"}],source_ref="fixture")
        plans.approve(self.db,self.p,rev,approval_ref="fixture")
        plans.activate(self.db,self.p,rev,expected_base=None)
        device=uid()
        bindings.confirm(self.db,self.p,"repository","github.com","repo-fixture",evidence_ref="fixture")
        bindings.confirm(self.db,self.p,"checkout",device,"checkout-fixture",evidence_ref="fixture")
        args={"fixture":True}
        scope=broker.Scope(self.p,rev,"A07","repo-fixture","feature/fixture",device,"checkout-fixture","project.test",broker.arguments_digest(args))
        grant=broker.issue(self.db,scope,owner_approval_ref="fixture",now=104,ttl=60)
        result=scheduler.claim(self.db,uid(),"account","fixture-chat",scope,grant,args,now=105,lease_seconds=60,enrolled_devices={device})
        self.assertEqual(result["status"],"CLAIMED");self.assertFalse(result["execution_dispatched"])
    def test_binding_conflict_or_wrong_origin_account(self):
        for obs in (self.obs(origin=OTHER),self.obs(account_scope="other"),self.obs(URL+"/project"),self.obs(now=80)):
            with self.assertRaises(ValueError):self.bind(observation=obs)
        bindings.confirm(self.db,self.other,"chat_conversation","account","fixture-chat",evidence_ref="fixture")
        with self.assertRaises(bindings.BindingConflict):self.bind()
    def test_catalog_not_authorization(self):
        with self.assertRaises(ValueError):self.prep(url=CHAT)
        with self.assertRaises(ValueError):h.prepare(self.db,uid(),self.other,origin=ORIGIN,account_scope="account",url=URL,catalog=self.catalog,now=102)
        with self.assertRaises(ValueError):self.prep(origin=OTHER)
    def test_exact_navigation_reopen_and_replay(self):
        self.bind()
        key,first=self.prep(url=CHAT)
        self.assertEqual(first["status"],"pending")
        self.assertFalse(first["navigation_dispatched"])
        self.db.close();self.db=sqlite3.connect(self.path)
        r=self.verify(key,observation=self.obs())
        self.assertEqual(r["status"],"verified")
        self.assertFalse(r["agent_running"]);self.assertFalse(r["execution_authorized"])
        self.assertTrue(self.verify(key,observation=self.obs())["replay"])
        self.assertEqual(self.prep(key,url=CHAT)[1]["status"],"verified")
        with self.assertRaises(ValueError):self.prep(key)
    def test_redirect_mismatch_terminal(self):
        for url in (URL+"/c/other", "https://chatgpt.com/g/g-p-87654321/project"):
            key,_=self.prep()
            self.assertEqual(self.verify(key,observation=self.obs(url))["reason"],"DESTINATION_MISMATCH")
            self.assertEqual(self.verify(key)["status"],"rejected")
    def test_wrong_origin_account_and_pre_request(self):
        for obs in (self.obs(URL,origin=OTHER),self.obs(URL,account_scope="other"),self.obs(URL,now=101),self.obs(URL,now=80)):
            key,_=self.prep()
            self.assertEqual(self.verify(key,observation=obs)["reason"],"OBSERVATION_UNVERIFIED")
    def test_expired_request_and_stale_catalog(self):
        key,_=self.prep(ttl=1)
        self.assertEqual(self.verify(key)["status"],"expired")
        key,_=self.prep(now=210,ttl=60)
        self.assertEqual(self.verify(key,now=221,observation=self.obs(URL,now=221))["reason"],"CATALOG_UNVERIFIED")
    def test_connection_never_implies_running(self):
        for connected,authenticated,ts,status in ((False,True,100,"disconnected"),(True,False,100,"unverified"),(True,True,50,"stale"),(True,True,101,"stale"),(True,True,100,"available"),(True,True,None,"stale")):
            r=h.adapter_status(connected=connected,authenticated=authenticated,observed_at=ts,now=100)
            self.assertEqual(r["status"],status);self.assertFalse(r["agent_running"]);self.assertFalse(r["execution_authorized"])
    def test_v6_migration_atomic(self):
        d=sqlite3.connect(":memory:")
        try:
            registry.configure(d)
            with registry.transaction(d):
                for i in range(1,7):getattr(registry,"_create_v"+str(i))(d)
                d.execute("PRAGMA user_version=6")
            def fail(db):
                db.execute("CREATE TABLE browser_handoffs(x)")
                raise RuntimeError("fixture")
            with patch.object(registry,"_create_v7",fail):
                with self.assertRaises(RuntimeError):registry.migrate(d)
            self.assertEqual(d.execute("PRAGMA user_version").fetchone()[0],6)
            self.assertIsNone(d.execute("SELECT 1 FROM sqlite_master WHERE name='browser_handoffs'").fetchone())
            self.assertEqual(registry.migrate(d),registry.SCHEMA_VERSION)
        finally:d.close()

if __name__=="__main__":unittest.main()
