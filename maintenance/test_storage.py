import tempfile
import unittest
from pathlib import Path
import os
import storage as s
class StorageTests(unittest.TestCase):
    def test_duplicates_and_nonduplicates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a").write_bytes(b"a"*8192);(p/"b").write_bytes(b"a"*8192);(p/"c").write_bytes(b"b"*8192)
            (p/"alias").symlink_to(p/"a")
            r=s.duplicates([p],seconds=3,min_size=1)
            self.assertEqual(r["group_count"],1)
            self.assertEqual(r["logical_duplicate_bytes"],8192)
    def test_hardlinks_not_counted_as_copies(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a").write_bytes(b"a"*8192);os.link(p/"a",p/"b")
            self.assertEqual(s.duplicates([p],seconds=3,min_size=1)["group_count"],0)
    def test_budget(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a").write_bytes(b"a"*8192);(p/"b").write_bytes(b"a"*8192)
            r=s.duplicates([p],seconds=3,budget=1,min_size=1)
            self.assertTrue(r["partial"]);self.assertEqual(r["group_count"],0)
    def test_inventory_no_symlink(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a").write_bytes(b"a"*8192);(p/"alias").symlink_to(p/"a")
            self.assertEqual(s.inventory(p,time.monotonic()+3)["files"],1)

    def test_target_rejects_symlink_ancestor(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"real").mkdir();(p/"real"/"data").mkdir()
            (p/"alias").symlink_to(p/"real",target_is_directory=True)
            self.assertIsNone(s.allowed_root(p,"alias/data"))
            self.assertIsNone(s.allowed_root(p,"../outside"))
            self.assertEqual(s.allowed_root(p,"real/data"),p/"real"/"data")
    def test_hash_deadline(self):
        import time
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture";p.write_bytes(b"x"*8192)
            with self.assertRaises(TimeoutError):s.fingerprint(p,p.stat(),True,time.monotonic()-1)
