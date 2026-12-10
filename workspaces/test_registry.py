import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch
import registry

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite"
        self.db=sqlite3.connect(self.path)
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def test_repeat_import_preserves_identity(self):
        registry.migrate(self.db)
        rows=[{"source_key":"one","display_name":"Music"},{"source_key":"two","display_name":"Music"}]
        a=registry.import_catalog(self.db,"fixture",rows)
        b=registry.import_catalog(self.db,"fixture",rows)
        self.assertEqual(a,b)
        self.assertEqual(len(set(a.values())),2)
        for value in a.values():self.assertEqual(str(uuid.UUID(value)),value)
        self.assertEqual(self.db.execute("SELECT count(*) FROM projects").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM catalog_records").fetchone()[0],2)
    def test_reopen_and_idempotent_migration(self):
        registry.migrate(self.db)
        row=[{"source_key":"one","display_name":"One"}]
        a=registry.import_catalog(self.db,"fixture",row)
        self.db.close();self.db=sqlite3.connect(self.path)
        self.assertEqual(registry.migrate(self.db),registry.SCHEMA_VERSION)
        self.assertEqual(registry.import_catalog(self.db,"fixture",row),a)
    def test_local_name_preserved(self):
        registry.migrate(self.db)
        a=registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"New"}])
        self.db.execute("UPDATE projects SET display_name='Local'");self.db.commit()
        self.assertEqual(registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"Remote"}]),a)
        self.assertEqual(self.db.execute("SELECT display_name FROM projects").fetchone()[0],"Local")
    def test_namespaces_are_not_bindings(self):
        registry.migrate(self.db)
        row=[{"source_key":"one","display_name":"One"}]
        self.assertNotEqual(registry.import_catalog(self.db,"fixtureA",row),registry.import_catalog(self.db,"fixtureB",row))
    def test_invalid_batch_no_partial_import(self):
        registry.migrate(self.db)
        with self.assertRaises(ValueError):
            registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"Valid"},{"source_key":"one","display_name":"Conflict"}])
        self.assertEqual(self.db.execute("SELECT count(*) FROM projects").fetchone()[0],0)
    def test_migration_rollback(self):
        def fail(db):
            db.execute("CREATE TABLE projects (project_id TEXT)")
            raise RuntimeError("fixture interruption")
        with patch.object(registry,"_create_v1",fail):
            with self.assertRaises(RuntimeError):registry.migrate(self.db)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0],0)
        self.assertEqual(registry.migrate(self.db),registry.SCHEMA_VERSION)
    def test_process_death_during_migration(self):
        self.db.close()
        p=subprocess.run([sys.executable,"-B","-c",
            "import sqlite3,sys,os,registry; d=sqlite3.connect(sys.argv[1]); registry.configure(d); d.execute('BEGIN IMMEDIATE'); registry._create_v1(d); d.execute('PRAGMA user_version=1'); os._exit(77)",
            str(self.path)],cwd=str(Path(registry.__file__).parent),capture_output=True)
        self.assertEqual(p.returncode,77,p.stderr)
        self.db=sqlite3.connect(self.path)
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0],0)
        self.assertEqual(registry.migrate(self.db),registry.SCHEMA_VERSION)
    def test_unknown_schema_preserved(self):
        self.db.execute("CREATE TABLE unrelated (x TEXT)");self.db.commit()
        with self.assertRaises(RuntimeError):registry.migrate(self.db)
        self.assertEqual(self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone()[0],"unrelated")
    def test_import_failure_rolls_back(self):
        registry.migrate(self.db)
        self.db.execute("CREATE TRIGGER fail_second BEFORE INSERT ON catalog_records WHEN NEW.source_key='two' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        self.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            registry.import_catalog(self.db,"fixture",[{"source_key":"one","display_name":"One"},{"source_key":"two","display_name":"Two"}])
        self.assertEqual(self.db.execute("SELECT count(*) FROM projects").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM catalog_records").fetchone()[0],0)

if __name__=="__main__":unittest.main()
