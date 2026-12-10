from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import registry
import bindings

class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        self.db=sqlite3.connect(self.path)
        registry.migrate(self.db)
        rows=[{"source_key":"one","display_name":"Music"},{"source_key":"two","display_name":"Music"}]
        ids=registry.import_catalog(self.db,"synthetic",rows)
        self.a,self.b=ids["one"],ids["two"]
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def bind(self,project,kind,authority,external_id):
        return bindings.confirm(self.db,project,kind,authority,external_id,evidence_ref="fixture:verified")
    def test_same_title_conversations_resolve_exactly(self):
        self.bind(self.a,"chat_conversation","fixture-account","chat-A")
        self.bind(self.b,"chat_conversation","fixture-account","chat-B")
        self.assertEqual(bindings.resolve(self.db,"chat_conversation","fixture-account","chat-A"),self.a)
        self.assertEqual(bindings.resolve(self.db,"chat_conversation","fixture-account","chat-B"),self.b)
        self.assertIsNone(bindings.resolve(self.db,"chat_conversation","fixture-account","Music"))
    def test_two_worktrees_remain_distinct_records(self):
        self.bind(self.a,"repository","github.com","immutable-id-1")
        self.bind(self.a,"checkout","device-fixture","worktree-A")
        self.bind(self.a,"checkout","device-fixture","worktree-B")
        self.assertEqual(bindings.resolve(self.db,"checkout","device-fixture","worktree-A"),self.a)
        self.assertEqual(bindings.resolve(self.db,"checkout","device-fixture","worktree-B"),self.a)
        self.assertEqual(self.db.execute("SELECT count(*) FROM confirmed_bindings WHERE kind='checkout'").fetchone()[0],2)
        self.assertIsNone(bindings.resolve(self.db,"checkout","other-device","worktree-A"))
    def test_repo_conflict_preserves_original(self):
        self.bind(self.a,"repository","github.com","immutable-id-1")
        with self.assertRaises(bindings.BindingConflict):
            self.bind(self.b,"repository","github.com","immutable-id-1")
        self.assertEqual(bindings.resolve(self.db,"repository","github.com","immutable-id-1"),self.a)
        self.assertEqual(self.db.execute("SELECT count(*) FROM binding_history").fetchone()[0],1)
    def test_duplicate_confirmation_is_idempotent(self):
        self.assertTrue(self.bind(self.a,"repository","github.com","immutable-id-1"))
        self.assertFalse(self.bind(self.a,"repository","github.com","immutable-id-1"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM binding_history").fetchone()[0],1)
    def test_rename_preserves_binding_and_history(self):
        self.bind(self.a,"chat_project","fixture-account","folder-1")
        self.assertTrue(bindings.rename(self.db,self.a,"New Music",evidence_ref="fixture:rename"))
        self.assertFalse(bindings.rename(self.db,self.a,"New Music",evidence_ref="fixture:rename"))
        self.assertEqual(bindings.resolve(self.db,"chat_project","fixture-account","folder-1"),self.a)
        self.assertEqual(self.db.execute("SELECT old_name,new_name FROM binding_history WHERE action='rename'").fetchone(),("Music","New Music"))
    def test_scope_must_match(self):
        self.bind(self.a,"chat_project","account-A","folder-1")
        self.bind(self.b,"chat_project","account-B","folder-1")
        self.assertIsNone(bindings.resolve(self.db,"chat_project","account-C","folder-1"))
    def test_invalid_confirmation_denied(self):
        for args in [(self.a,"bad","scope","id"),(self.a,"repository","","id"),(self.a,"repository","scope","")]:
            with self.assertRaises(ValueError):self.bind(*args)
        self.assertEqual(self.db.execute("SELECT count(*) FROM confirmed_bindings").fetchone()[0],0)
    def test_concurrent_conflict_only_one_winner(self):
        def write(p):
            with sqlite3.connect(self.path) as db:
                try:
                    return bindings.confirm(db,p,"repository","github.com","race-id",evidence_ref="fixture:race")
                except bindings.BindingConflict:return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(write,[self.a,self.b]))
        self.assertEqual(sorted(map(str,result)),["True","conflict"])
        self.assertIn(bindings.resolve(self.db,"repository","github.com","race-id"),[self.a,self.b])
    def test_v1_upgrade_preserves_ids_and_rolls_back(self):
        p=Path(self.tmp.name)/"v1.sqlite"
        with sqlite3.connect(p) as db:
            registry.configure(db)
            with registry.transaction(db):
                registry._create_v1(db)
                db.execute("PRAGMA user_version=1")
                db.execute("INSERT INTO projects(project_id,display_name) VALUES (?,?)",(self.a,"Old"))
                db.execute("INSERT INTO catalog_records VALUES (?,?,?)",("fixture","old",self.a))
            def fail(conn):
                conn.execute("CREATE TABLE confirmed_bindings (x TEXT)")
                raise RuntimeError("migration interruption")
            with patch.object(registry,"_create_v2",fail):
                with self.assertRaises(RuntimeError):registry.migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='confirmed_bindings'").fetchone())
            registry.migrate(db)
            self.assertEqual(registry.import_catalog(db,"fixture",[{"source_key":"old","display_name":"Old"}]),{"old":self.a})
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],registry.SCHEMA_VERSION)

if __name__=="__main__":unittest.main()
