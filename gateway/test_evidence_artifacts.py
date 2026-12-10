import hashlib
import tempfile
import unittest
from pathlib import Path
from evidence_artifacts import verify_artifact

class ArtifactTests(unittest.TestCase):
    def test_artifact_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "result.txt"
            target.write_bytes(b"abc")
            record = dict(run_id="r", step_id="s", evidence_id="e",
                          observed_at_utc="2026-12-11T00:00:00Z",
                          source="controller", claim="artifact", status="executed",
                          acceptance_criterion="digest matches",
                          artifact=dict(path="result.txt", byte_length=3,
                                        sha256=hashlib.sha256(b"abc").hexdigest(),
                                        media_type="text/plain"))
            self.assertTrue(verify_artifact(root, record))
            target.write_bytes(b"xyz")
            self.assertFalse(verify_artifact(root, record))
            target.unlink()
            with self.assertRaises(FileNotFoundError):
                verify_artifact(root, record)
            with tempfile.TemporaryDirectory() as outside:
                external = Path(outside) / "result.txt"
                external.write_bytes(b"abc")
                target.symlink_to(external)
                with self.assertRaises(OSError):
                    verify_artifact(root, record)
                (root / "escape").symlink_to(outside, target_is_directory=True)
                record["artifact"]["path"] = "escape/result.txt"
                with self.assertRaises(OSError):
                    verify_artifact(root, record)

if __name__ == "__main__":
    unittest.main()
