import sqlite3
import tempfile
import unittest
from pathlib import Path
from evidence_store import EvidenceStore

class StoreTests(unittest.TestCase):
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.sqlite"
            store = EvidenceStore(path)
            record = dict(run_id="r", step_id="s", evidence_id="e",
                          observed_at_utc="2026-12-11T00:00:00Z",
                          source="controller", claim="observed", status="executed",
                          acceptance_criterion="exit zero")
            store.append(record)
            with self.assertRaises(sqlite3.IntegrityError):
                store.append(dict(record, claim="replacement"))
            store.append(dict(record, evidence_id="e2"))
            store.append(dict(record, run_id="other"))
            reopened = EvidenceStore(path)
            page = reopened.history("r", limit=1)
            self.assertEqual(page["records"], [record])
            self.assertEqual(reopened.history("r", after=page["next_cursor"])["records"],
                             [dict(record, evidence_id="e2")])
            self.assertEqual(len(reopened.history("other")["records"]), 1)
            self.assertEqual(reopened.history("missing")["records"], [])
            with self.assertRaises(ValueError):
                reopened.history("r", limit=0)
            with self.assertRaises(ValueError):
                reopened.append(dict(record, source="model", status="verified"))

if __name__ == "__main__":
    unittest.main()
