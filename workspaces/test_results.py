import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
import uuid
from unittest.mock import patch
import registry,bindings,plans,broker,scheduler,results

def uid():return str(uuid.uuid4())

class ResultsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve()/"evidence";self.root.mkdir(mode=0o700)
        self.path=self.root.parent/"fixture.sqlite"
        self.db=sqlite3.connect(self.path);registry.migrate(self.db)
        self.p=registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"One"}])["one"]
        self.dev=uid()
        for kind,authority,ident in (("repository","github.com","fixture-repo"),("checkout",self.dev,"fixture-checkout"),("chat_conversation","account","fixture-chat")):
            bindings.confirm(self.db,self.p,kind,authority,ident,evidence_ref="fixture")
        tasks=[{"id":i,"title":i,"depends_on":d,"acceptance":"fixture","rollback":"hold"} for i,d in (("A",[]),("B",["A"]))]
        self.rev=plans.import_draft(self.db,self.p,tasks,source_ref="fixture")
        plans.approve(self.db,self.p,self.rev,approval_ref="fixture");plans.activate(self.db,self.p,self.rev,expected_base=None)
        self.args={"tested_sha":"a"*40}
        self.scope=broker.Scope(self.p,self.rev,"A","fixture-repo","feature/fixture",self.dev,"fixture-checkout","project.test",broker.arguments_digest(self.args))
        g=broker.issue(self.db,self.scope,owner_approval_ref="fixture",now=100,ttl=120)
        r=scheduler.claim(self.db,uid(),"account","fixture-chat",self.scope,g,self.args,now=101,lease_seconds=60,enrolled_devices={self.dev})
        self.run=r["run_id"];self.generation=r["generation"]
        self.dest=self.root/self.p/"A"/self.run
        for d in (self.root/self.p,self.root/self.p/"A",self.dest):d.mkdir(mode=0o700)
        self.artifact=self.dest/"tests.txt"
        self.artifact.write_bytes(b"fixture test passed\n");self.artifact.chmod(0o600)
        self.doc={"schema_version":2,"project":self.p,"task":"A","run_id":self.run,
                  "created_at":"2026-12-11T10:00:00+00:00","evidence_class":"fixture",
                  "plan_digest":self.rev,"tested_sha":self.args["tested_sha"],"exit_code":0,
                  "items":[{"file":"tests.txt","sha256":hashlib.sha256(self.artifact.read_bytes()).hexdigest(),"size":self.artifact.stat().st_size,"kind":"test_evidence"}]}
        self.digest=self.write()
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def write(self):
        raw=json.dumps(self.doc).encode();p=self.dest/"manifest.json";p.write_bytes(raw);p.chmod(0o600)
        return hashlib.sha256(raw).hexdigest()
    def inspect(self):return results.inspect(self.root,self.p,"A",self.run)
    def complete(self,digest=None,now=105):
        return results.complete_test(self.db,self.root,self.run,self.generation,self.scope,self.args,trusted_manifest_digest=digest or self.digest,now=now)
    def view(self):return results.projection(self.db,self.p,root=self.root,now=105)
    def test_verified_receipt_reopen_next_task(self):
        self.assertTrue(self.complete());self.assertFalse(self.complete())
        self.db.close();self.db=sqlite3.connect(self.path)
        p=self.view();self.assertEqual(p["next_task"],"B");self.assertEqual(p["verified_receipt_count"],1)
        self.assertEqual(p["runs"][0]["status"],"receipt_verified");self.assertFalse(p["runs"][0]["agent_running"])
    def test_missing_evidence_denies_completion(self):
        self.artifact.unlink()
        self.assertEqual(self.inspect()["items"][0]["status"],"missing")
        with self.assertRaises(ValueError):self.complete()
        self.assertEqual(self.db.execute("SELECT state FROM scheduler_runs").fetchone()[0],"claimed")
    def test_changed_artifact_denies_and_invalidates_projection(self):
        self.assertTrue(self.complete())
        self.artifact.write_bytes(b"changed")
        self.assertEqual(self.inspect()["items"][0]["status"],"changed")
        self.assertEqual(self.view()["status"],"reconciliation_required")
        self.assertIsNone(self.view()["next_task"])
        with self.assertRaises(ValueError):self.complete()
    def test_wrong_sha_or_plan_or_exit_denied(self):
        for field,value in (("tested_sha","b"*40),("plan_digest","c"*64),("exit_code",1),("exit_code",False),("schema_version",1)):
            old=self.doc[field];self.doc[field]=value;digest=self.write()
            with self.assertRaises(ValueError):self.complete(digest)
            self.doc[field]=old
        self.assertEqual(self.db.execute("SELECT count(*) FROM verified_results").fetchone()[0],0)
    def test_wrong_manifest_digest_and_expired_run(self):
        with self.assertRaises(ValueError):self.complete("f"*64)
        with self.assertRaises(ValueError):self.complete(now=161)
    def test_symlink_and_hardlink_and_permissions(self):
        self.artifact.chmod(0o644);self.assertEqual(self.inspect()["items"][0]["status"],"unsafe")
        self.artifact.chmod(0o600)
        target=self.root.parent/"other";self.artifact.rename(target);self.artifact.symlink_to(target)
        self.assertEqual(self.inspect()["items"][0]["status"],"unsafe")
        self.artifact.unlink();os.link(target,self.artifact)
        self.assertEqual(self.inspect()["items"][0]["status"],"unsafe")
    def test_traversal_and_duplicate_entries(self):
        for name in ("../tests.txt","/etc/passwd","manifest.json"):
            self.doc["items"][0]["file"]=name;self.write()
            with self.assertRaises(ValueError):self.inspect()
        self.doc["items"][0]["file"]="tests.txt";self.doc["items"]*=2;self.write()
        with self.assertRaises(ValueError):self.inspect()
    def test_index_and_legacy_manifest(self):
        self.doc["schema_version"]=1;self.doc["plan_git_blob"]="a"*40;self.write()
        rows=results.index(self.root,self.p)
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]["integrity_verified"])
        self.assertEqual(rows[0]["schema_version"],1)
        self.assertEqual(rows,results.index(self.root,self.p))
    def test_invalid_manifest_shown_not_omitted(self):
        self.doc["run_id"]=uid();self.write()
        self.assertEqual(results.index(self.root,self.p)[0]["status"],"invalid_manifest")
    def test_unverified_legacy_completion_not_eligible(self):
        scheduler.record_verified_completion(self.db,self.run,self.generation,evidence_digest="a"*64,now=105)
        self.assertEqual(self.view()["status"],"reconciliation_required")
        self.assertEqual(self.view()["verified_receipt_count"],0)
        self.assertIsNone(self.view()["next_task"])
    def test_symlink_run_denied(self):
        target=self.root.parent/"moved";self.dest.rename(target);self.dest.symlink_to(target,target_is_directory=True)
        self.assertEqual(results.index(self.root,self.p)[0]["status"],"invalid_manifest")
    def test_v7_migration_rollback(self):
        d=sqlite3.connect(":memory:")
        try:
            registry.configure(d)
            with registry.transaction(d):
                for i in range(1,8):getattr(registry,"_create_v"+str(i))(d)
                d.execute("PRAGMA user_version=7")
            def fail(db):
                db.execute("CREATE TABLE verified_results(x)")
                raise RuntimeError("fixture")
            with patch.object(registry,"_create_v8",fail):
                with self.assertRaises(RuntimeError):registry.migrate(d)
            self.assertEqual(d.execute("PRAGMA user_version").fetchone()[0],7)
            self.assertIsNone(d.execute("SELECT 1 FROM sqlite_master WHERE name='verified_results'").fetchone())
            self.assertEqual(registry.migrate(d),8)
        finally:d.close()

if __name__=="__main__":unittest.main()
