import tempfile
import unittest
from pathlib import Path

from dashboard import evidence_snapshot
from evidence_store import EvidenceStore


class DashboardEvidenceTests(unittest.TestCase):
    def test_absent_ledger_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            self.assertEqual(evidence_snapshot(path)["state"], "not_initialized")
            self.assertFalse(path.exists())

    def test_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            store = EvidenceStore(path)
            record = dict(run_id="r", step_id="s", evidence_id="e",
                          observed_at_utc="2026-12-11T00:00:00Z",
                          source="controller", claim="private output",
                          status="verified", acceptance_criterion="policy_tests",
                          artifact=dict(path="private/file.txt", byte_length=1,
                                        sha256="a"*64, media_type="text/plain"))
            store.append(record)
            result = evidence_snapshot(path)
            self.assertEqual(result["state"], "available")
            row = result["records"][0]
            self.assertEqual(row["status"], "verified")
            self.assertTrue(row["artifact_registered"])
            self.assertNotIn("claim", row)
            self.assertNotIn("artifact", row)
            self.assertNotIn("private", str(result))

    def test_corrupt_ledger_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            path.write_text("not a database")
            self.assertEqual(evidence_snapshot(path), {"state":"unavailable","records":[]})

if __name__ == "__main__":
    unittest.main()
