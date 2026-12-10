from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import registry
import plans

def task(i,deps=(),acceptance="fixture passes"):
    return {"id":i,"title":"Task "+i,"depends_on":list(deps),"acceptance":acceptance,"rollback":"Record failure"}

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        ids=registry.import_catalog(self.db,"fixture",[
            {"source_key":"one","display_name":"One"},
            {"source_key":"two","display_name":"Two"}])
        self.a,self.b=ids["one"],ids["two"]
    def tearDown(self):
        self.db.close();self.tmp.cleanup()
    def draft(self,tasks=None,parent=None):
        return plans.import_draft(self.db,self.a,tasks or [task("A"),task("B",["A"])],
                                  source_ref="fixture:foundry",parent_digest=parent)
    def approve(self,digest):
        return plans.approve(self.db,self.a,digest,approval_ref="fixture:owner")
    def start(self):
        d=self.draft();self.approve(d);plans.activate(self.db,self.a,d,expected_base=None);return d
    def test_cycle_missing_and_duplicate_rejected(self):
        for tasks in ([task("A",["B"]),task("B",["A"])],[task("A",["X"])],[task("A"),task("A")],[task("A",["A"])],[task("A"),task("B",["A","A"])]):
            with self.assertRaises(ValueError):self.draft(tasks)
        self.assertEqual(self.db.execute("SELECT count(*) FROM plan_revisions").fetchone()[0],0)
    def test_canonical_draft_idempotent(self):
        a=self.draft([task("C",["A","B"]),task("B"),task("A")])
        b=self.draft([task("A"),task("B"),task("C",["B","A"])])
        self.assertEqual(a,b)
        self.assertEqual(self.db.execute("SELECT count(*) FROM plan_revisions").fetchone()[0],1)
    def test_draft_cannot_activate_without_approval(self):
        d=self.draft()
        with self.assertRaises(ValueError):plans.activate(self.db,self.a,d,expected_base=None)
        self.assertEqual(self.db.execute("SELECT count(*) FROM active_plans").fetchone()[0],0)
    def test_approval_and_revision_immutable(self):
        d=self.start()
        self.assertFalse(self.approve(d))
        with self.assertRaises(ValueError):plans.approve(self.db,self.a,d,approval_ref="different")
        for sql in ("UPDATE plan_revisions SET document='{}'","DELETE FROM plan_revisions","UPDATE plan_approvals SET approval_ref='other'","DELETE FROM plan_approvals"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)
            self.db.rollback()
        self.assertEqual(plans.active_document(self.db,self.a,expected_digest=d)["tasks"][0]["id"],"A")
    def test_changed_acceptance_needs_new_approval(self):
        old=self.start()
        new=self.draft([task("A",acceptance="new criteria"),task("B",["A"])],parent=old)
        self.assertNotEqual(old,new)
        with self.assertRaises(ValueError):plans.activate(self.db,self.a,new,expected_base=old)
        self.approve(new);plans.activate(self.db,self.a,new,expected_base=old)
        with self.assertRaises(ValueError):plans.active_document(self.db,self.a,expected_digest=old)
        self.assertEqual(plans.active_document(self.db,self.a,expected_digest=new)["tasks"][0]["acceptance"],"new criteria")
    def test_other_project_cannot_approve_or_use_revision(self):
        d=self.start()
        with self.assertRaises(ValueError):plans.approve(self.db,self.b,d,approval_ref="fixture:other")
        with self.assertRaises(ValueError):plans.active_document(self.db,self.b,expected_digest=d)
    def test_stale_successor_blocked(self):
        old=self.start();new=self.draft([task("A",acceptance="new")],parent=old)
        other=self.draft([task("A",acceptance="other")],parent=old)
        self.approve(new);self.approve(other)
        plans.activate(self.db,self.a,new,expected_base=old)
        with self.assertRaises(ValueError):plans.activate(self.db,self.a,other,expected_base=old)
    def test_race_only_one_successor(self):
        old=self.start();a=self.draft([task("A",acceptance="new")],parent=old);b=self.draft([task("A",acceptance="other")],parent=old)
        self.approve(a);self.approve(b)
        def activate(d):
            db=sqlite3.connect(self.path)
            try:
                return plans.activate(db,self.a,d,expected_base=old)
            except ValueError:return "stale"
            finally:db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(map(str,pool.map(activate,[a,b]))),["True","stale"])
    def test_v2_migration_rollback_and_preservation(self):
        p=Path(self.tmp.name)/"v2.sqlite"
        db=sqlite3.connect(p)
        try:
            registry.configure(db)
            with registry.transaction(db):
                registry._create_v1(db);registry._create_v2(db)
                db.execute("PRAGMA user_version=2")
                db.execute("INSERT INTO projects(project_id,display_name) VALUES (?,?)",(self.a,"One"))
            def fail(conn):
                conn.execute("CREATE TABLE plan_revisions (x TEXT)")
                raise RuntimeError("fixture failure")
            with patch.object(registry,"_create_v3",fail):
                with self.assertRaises(RuntimeError):registry.migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],2)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_revisions'").fetchone())
            registry.migrate(db)
            self.assertEqual(db.execute("SELECT project_id FROM projects").fetchone()[0],self.a)
        finally:db.close()
    def test_reopen_exact_snapshot(self):
        d=self.start();self.db.close();self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        self.assertEqual(plans.active_document(self.db,self.a,expected_digest=d)["project_id"],self.a)

if __name__=="__main__":unittest.main()
