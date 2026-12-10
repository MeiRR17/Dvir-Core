"""Local controller-owned evidence ledger. Database directory must be trusted."""
import json
import sqlite3
from contextlib import closing
from evidence import validate_record

class EvidenceStore:
    def __init__(self, database):
        self.database = database
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS evidence (
                run_id TEXT NOT NULL, step_id TEXT NOT NULL,
                evidence_id TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY(run_id, evidence_id))""")
            db.execute("CREATE INDEX IF NOT EXISTS evidence_steps ON evidence(run_id, step_id)")

    def connect(self):
        return sqlite3.connect(self.database, timeout=10)

    def append(self, record):
        """Only trusted controller code may call this method; not an MCP endpoint."""
        validate_record(record)
        payload = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO evidence VALUES (?, ?, ?, ?)",
                       (record["run_id"], record["step_id"], record["evidence_id"], payload))

    def history(self, run_id, limit=100, after=0):
        """Return a bounded page in insertion order with a continuation cursor."""
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("invalid limit")
        if type(after) is not int or after < 0:
            raise ValueError("invalid cursor")
        with closing(self.connect()) as db:
            rows = db.execute("SELECT rowid, payload FROM evidence WHERE run_id=? AND rowid>? ORDER BY rowid LIMIT ?",
                              (run_id, after, limit+1)).fetchall()
        page = rows[:limit]
        return {"records": [validate_record(json.loads(payload)) for _, payload in page],
                "next_cursor": page[-1][0] if len(rows)>limit else None}
