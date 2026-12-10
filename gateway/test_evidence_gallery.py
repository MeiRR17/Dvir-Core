import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from evidence_gallery import read_screenshot
from evidence_screenshots import archive_png
from evidence_store import EvidenceStore
from test_evidence_screenshots import PNG

class GalleryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "evidence-artifacts"
        self.root.mkdir(mode=0o700)
        self.db = base / "evidence.sqlite"
        self.store = EvidenceStore(self.db)
        self.record = archive_png(self.root, self.store, "run", "step", PNG, owner_approved=True)
        self.eid = self.record["evidence_id"]
        self.target = self.root / self.record["artifact"]["path"]

    def test_archive_to_gallery(self):
        self.assertEqual(read_screenshot(self.db, self.root, "run", self.eid), PNG)

    def test_changed_image_rejected(self):
        data = self.target.read_bytes()
        self.target.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        with self.assertRaises(ValueError):
            read_screenshot(self.db, self.root, "run", self.eid)

    def test_missing_image_rejected(self):
        self.target.unlink()
        with self.assertRaises(OSError):
            read_screenshot(self.db, self.root, "run", self.eid)

    def test_wrong_run_rejected(self):
        with self.assertRaises(FileNotFoundError):
            read_screenshot(self.db, self.root, "other", self.eid)

    def test_invalid_identifier_rejected(self):
        with self.assertRaises(ValueError):
            read_screenshot(self.db, self.root, "../run", self.eid)

    def test_symlink_rejected_even_with_matching_bytes(self):
        external = self.root.parent / "external.png"
        external.write_bytes(PNG)
        self.target.unlink()
        self.target.symlink_to(external)
        with self.assertRaises(OSError):
            read_screenshot(self.db, self.root, "run", self.eid)


    def test_run_directory_symlink_rejected(self):
        original = self.root / "run"
        moved = self.root.parent / "moved-run"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(OSError):
            read_screenshot(self.db, self.root, "run", self.eid)

    def test_root_directory_symlink_rejected(self):
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            read_screenshot(self.db, alias, "run", self.eid)

    def test_nonregular_fifo_rejected_without_waiting_for_writer(self):
        self.target.unlink()
        os.mkfifo(self.target)
        with self.assertRaises(ValueError):
            read_screenshot(self.db, self.root, "run", self.eid)

    def test_missing_ledger_is_not_created(self):
        missing = self.db.parent / "missing.sqlite"
        with self.assertRaises(sqlite3.OperationalError):
            read_screenshot(missing, self.root, "run", self.eid)
        self.assertFalse(missing.exists())

if __name__ == "__main__":
    unittest.main()
