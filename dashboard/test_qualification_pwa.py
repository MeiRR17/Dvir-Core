"""Strict qualification staging tests; no server or live release."""
import tempfile
import unittest
from pathlib import Path
from dashboard.qualification_pwa import REQUIRED, inventory, staged_pwa

class PWAStagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/"dashboard").mkdir()
        self.source=self.root/"dashboard-refine/dist"
        self.target=self.root/"dashboard/refine"

    def build(self):
        self.source.mkdir(parents=True)
        for name in REQUIRED:
            (self.source/name).write_text(name)
        (self.source/"assets").mkdir()
        for name in ("index-example.js","index-example.css"):
            (self.source/"assets"/name).write_text(name)

    def test_missing_build_denied_before_staging(self):
        with self.assertRaises(RuntimeError):
            with staged_pwa(self.root):self.fail("missing build admitted")
        self.assertFalse(self.target.exists())

    def test_stage_verify_and_cleanup(self):
        self.build()
        with staged_pwa(self.root) as target:
            self.assertEqual(inventory(self.source),inventory(target))
        self.assertFalse(self.target.exists())
        self.assertTrue(self.source.exists())

    def test_cleanup_after_failed_qualification(self):
        self.build()
        with self.assertRaisesRegex(ValueError,"test failure"):
            with staged_pwa(self.root):
                raise ValueError("test failure")
        self.assertFalse(self.target.exists())

    def test_existing_exact_stage_retained(self):
        self.build()
        import shutil
        shutil.copytree(self.source,self.target)
        with staged_pwa(self.root):pass
        self.assertTrue(self.target.is_dir())

    def test_stale_stage_not_overwritten(self):
        self.build()
        import shutil
        shutil.copytree(self.source,self.target)
        (self.target/"index.html").write_text("stale")
        with self.assertRaisesRegex(RuntimeError,"differs"):
            with staged_pwa(self.root):self.fail("stale stage admitted")
        self.assertEqual((self.target/"index.html").read_text(),"stale")

    def test_symlink_denied(self):
        self.build()
        self.target.symlink_to(self.source,target_is_directory=True)
        with self.assertRaises(RuntimeError):
            with staged_pwa(self.root):self.fail("symlink admitted")
        self.assertTrue(self.target.is_symlink())

if __name__=="__main__":unittest.main()
