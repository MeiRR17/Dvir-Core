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

    def test_registered_recheck_is_bounded_private_and_metadata_only(self):
        import os
        from evidence_artifacts import recheck_registered_artifact, MAX_RECHECK_BYTES
        from evidence_store import EvidenceStore
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/"archive"
            archive.mkdir(mode=0o700)
            target=archive/"private.txt"
            target.write_bytes(b"abc")
            target.chmod(0o600)
            store=EvidenceStore(root/"evidence.sqlite")
            record=dict(run_id="r",step_id="s",evidence_id="e",
                        observed_at_utc="2026-12-11T00:00:00Z",
                        source="controller",claim="PRIVATE CLAIM",status="executed",
                        acceptance_criterion="test",commit_sha="a"*40,
                        artifact=dict(path="private.txt",byte_length=3,
                                      sha256=hashlib.sha256(b"abc").hexdigest(),media_type="text/plain"))
            store.append(record)
            def check(eid="e"):
                return recheck_registered_artifact(root/"evidence.sqlite",archive,"r",eid)
            result=check()
            self.assertEqual(result["state"],"digest_matches")
            self.assertFalse(result["commit_reverified"])
            self.assertFalse(result["execution_authorized"])
            self.assertNotIn("private.txt",str(result))
            self.assertNotIn("PRIVATE",str(result))
            target.write_bytes(b"xyz")
            self.assertEqual(check()["state"],"integrity_mismatch")
            target.write_bytes(b"abc")
            target.chmod(0o644)
            self.assertEqual(check()["state"],"unavailable_or_unsafe")
            target.chmod(0o600)
            os.link(target,archive/"other")
            self.assertEqual(check()["state"],"unavailable_or_unsafe")
            (archive/"other").unlink()
            target.unlink()
            self.assertEqual(check()["state"],"missing")
            external=root/"external"
            external.write_bytes(b"abc")
            target.symlink_to(external)
            self.assertEqual(check()["state"],"unavailable_or_unsafe")
            store.append(dict(record,evidence_id="large",artifact=dict(record["artifact"],byte_length=MAX_RECHECK_BYTES+1)))
            self.assertEqual(check("large")["state"],"size_limit")
            with self.assertRaises(ValueError):
                check("../external")
            with self.assertRaises(FileNotFoundError):
                check("unknown")

if __name__ == "__main__":
    unittest.main()
