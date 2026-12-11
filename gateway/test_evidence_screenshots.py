import base64
import tempfile
import unittest
from pathlib import Path
from evidence_screenshots import archive_png, capture_dashboard
from evidence_store import EvidenceStore
from evidence_artifacts import verify_artifact

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII=")

class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "archive"
        self.root.mkdir(mode=0o700)
        self.store = EvidenceStore(Path(self.tmp.name) / "ledger.sqlite")

    def test_capture_requires_approval_before_browser_import(self):
        with self.assertRaises(PermissionError):
            capture_dashboard(self.root, self.store, "run", "step")
        with self.assertRaises(PermissionError):
            archive_png(self.root, self.store, "run", "step", PNG)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_archive(self):
        record = archive_png(self.root, self.store, "run", "step", PNG, owner_approved=True)
        self.assertEqual(record["status"], "executed")
        self.assertTrue(verify_artifact(self.root, record))
        self.assertEqual(self.store.history("run")["records"], [record])
        target = self.root / record["artifact"]["path"]
        self.assertEqual(target.read_bytes(), PNG)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_linked_archive_persists_context(self):
        plan_id = "12345678-1234-4321-abcd-123456789abc"
        record = archive_png(self.root, self.store, "run", "step", PNG,
                             owner_approved=True, project="Dvir-Core", plan_id=plan_id)
        self.assertEqual(record["project"], "Dvir-Core")
        self.assertEqual(record["plan_id"], plan_id)
        self.assertEqual(self.store.history("run")["records"], [record])
        with self.assertRaises(ValueError):
            archive_png(self.root, self.store, "bad-run", "step", PNG,
                        owner_approved=True, project="Dvir-Core")
        self.assertFalse((self.root / "bad-run").exists())

    def test_invalid_input(self):
        for run, data in (("../escape", PNG), ("run", b"not an image")):
            with self.subTest(run=run), self.assertRaises(ValueError):
                archive_png(self.root, self.store, run, "step", data, owner_approved=True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_symlink_escape(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir(mode=0o700)
        (self.root / "run").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            archive_png(self.root, self.store, "run", "step", PNG, owner_approved=True)
        self.assertEqual(list(outside.iterdir()), [])

    def test_failed_registration_removes_image(self):
        class FailingStore:
            def append(self, record):
                raise IOError("ledger failure")
        with self.assertRaises(IOError):
            archive_png(self.root, FailingStore(), "run", "step", PNG, owner_approved=True)
        self.assertEqual(list((self.root / "run").iterdir()), [])

if __name__ == "__main__":
    unittest.main()
