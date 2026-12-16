"""Controller-provisioned, local synthetic pilot only. No remote authentication.

Bind a private stdio launch credential to exact immutable A8 fixture submissions.
The credential is supplied by the trusted local launcher, never by MCP tool
arguments. All regular operations verify the current grant in the backend.
Same-UID hostile processes and direct trusted SQLite/worker access are outside
this local boundary. Provider execution and non-fixture data are not admitted.
"""
import contextlib
import contextvars
import hashlib
import json
import math
import re
import time

from workflows.api import WorkflowAPI
from workflows.contract import canonical, digest
from workflows.ledger import Ledger, event
from workflows.library import fixture

PRINCIPAL = "fixture-owner"
PROJECT = "fixture"
OPS = frozenset({"submit", "status", "events", "artifacts", "cancel"})
KEY = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
TOKEN = re.compile(r"[a-f0-9]{64}\Z")
FIELDS = {"workflow_id", "workflow_version", "definition_digest",
          "input_digest", "idempotency_key", "inputs"}

SCHEMA = """CREATE TABLE IF NOT EXISTS mcp_pilot_grants (
 request_key TEXT PRIMARY KEY, session_hash TEXT NOT NULL,
 principal TEXT NOT NULL, project TEXT NOT NULL, workflow_id TEXT NOT NULL,
 workflow_version TEXT NOT NULL, definition_digest TEXT NOT NULL,
 input_digest TEXT NOT NULL, request_digest TEXT NOT NULL,
 goal TEXT NOT NULL, definition_json TEXT NOT NULL,
 expires REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
 CHECK(revoked IN (0,1)))"""

# These triggers are installed ONLY in a disposable pilot ledger. They protect
# the real A8 dispatcher and subprocess steps, which reopen the same DB.
# SQL clock has millisecond-scale resolution; deny slightly before expiry.
def install_guards(db):
    match = """g.request_key=r.request_key AND g.principal=r.principal
       AND g.project=r.project AND g.definition_digest=r.definition_digest
       AND g.request_digest=r.request_digest AND g.goal=r.goal
       AND g.definition_json=r.definition AND g.revoked=0
       AND g.expires>(julianday('now')-2440587.5)*86400.0+0.01"""
    # Any run inserted into the pilot-only ledger must match a current grant.
    insert_match = match.replace("r.", "NEW.")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS pilot_insert_guard
      BEFORE INSERT ON runs WHEN NOT EXISTS
       (SELECT 1 FROM mcp_pilot_grants g WHERE {insert_match})
      BEGIN SELECT RAISE(ABORT,'pilot admission denied'); END""")
    # The binding cannot be rewritten by an ordinary runtime update.
    db.execute("""CREATE TRIGGER IF NOT EXISTS pilot_run_binding_immutable
      BEFORE UPDATE OF id,principal,project,request_key,request_digest,
                       definition,definition_digest,goal ON runs
      BEGIN SELECT RAISE(ABORT,'pilot binding immutable'); END""")
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS pilot_lease_guard
      BEFORE UPDATE OF state ON runs WHEN NEW.state='running'
      AND NOT EXISTS (SELECT 1 FROM mcp_pilot_grants g WHERE {insert_match})
      BEGIN SELECT RAISE(ABORT,'pilot admission denied'); END""")
    # Check again at both worker step acquisition and output commit. Revocation
    # may race process creation, but no new step/receipt can commit after it.
    db.execute(f"""CREATE TRIGGER IF NOT EXISTS pilot_node_guard
      BEFORE UPDATE OF state,output,output_digest ON nodes
      WHEN NEW.state IN ('running','succeeded','retry_pending','failed')
      AND NOT EXISTS (SELECT 1 FROM runs r JOIN mcp_pilot_grants g ON {match}
                      WHERE r.id=NEW.run_id)
      BEGIN SELECT RAISE(ABORT,'pilot admission denied'); END""")

def session_hash(token):
    if not isinstance(token, str) or TOKEN.fullmatch(token) is None:
        raise PermissionError("pilot session unavailable")
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def validate_request(req, *, integrated=True):
    if integrated is not True:
        raise PermissionError("guarded pilot requires integrated execution")
    if type(req) is not dict or set(req) != FIELDS:
        raise ValueError("exact bound submission required")
    definition = fixture()
    if (req["workflow_id"], req["workflow_version"], req["definition_digest"]) != (
        definition["id"], definition["version"], digest(definition)):
        raise PermissionError("workflow not qualified")
    key = req["idempotency_key"]
    if not isinstance(key, str) or KEY.fullmatch(key) is None:
        raise ValueError("invalid idempotency key")
    inputs = req["inputs"]
    if type(inputs) is not dict or set(inputs) != {"goal"}:
        raise ValueError("invalid fixture input")
    goal = inputs["goal"]
    if not isinstance(goal, str) or not 1 <= len(goal) <= 2000 or not goal.strip():
        raise ValueError("invalid fixture goal")
    if req["input_digest"] != digest(inputs):
        raise PermissionError("input digest mismatch")
    return digest({"definition": definition, "goal": goal, "mode":"integrated-fixture"})

def provision_fixture_grant(root, token, req, expires, *, integrated=True):
    """Trusted launcher/test only, not exposed by the MCP server."""
    fingerprint = validate_request(req, integrated=integrated)
    hashed = session_hash(token)
    now = time.time()
    if type(expires) not in (int, float) or not math.isfinite(expires) or not now < expires <= now + 3600:
        raise ValueError("invalid grant expiry")
    ledger = Ledger(root)
    with ledger.tx() as db:
        db.execute(SCHEMA)
        install_guards(db)
        # No replacing or transferring an existing key/grant to another session.
        db.execute("INSERT INTO mcp_pilot_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                   (req["idempotency_key"], hashed, PRINCIPAL, PROJECT,
                    req["workflow_id"], req["workflow_version"], req["definition_digest"],
                    req["input_digest"], fingerprint, req["inputs"]["goal"], canonical(fixture()), expires))

def revoke_fixture_grant(root, key):
    """Trusted controller only; serialized with guarded writes."""
    with Ledger(root).tx() as db:
        db.execute("UPDATE mcp_pilot_grants SET revoked=1 WHERE request_key=?", (key,))
        # A queued revoked request is never leased. This is policy denial,
        # not a user cancellation or proof of stopping an active process.
        for row in db.execute("SELECT r.id FROM runs r LEFT JOIN integration_links i ON i.run_id=r.id WHERE r.request_key=? AND r.state='queued' AND (i.phase IS NULL OR i.phase='new')",(key,)).fetchall():
            db.execute("UPDATE runs SET state='failed',reason='pilot grant revoked' WHERE id=?",(row["id"],))
            event(db,row["id"],"failed",{"reason":"pilot grant revoked"})

class GuardedLedger(Ledger):
    """Reuse A8 writes; recheck a request-bound policy inside their transaction."""
    def __init__(self, root):
        self.guard = contextvars.ContextVar("pilot_guard", default=None)
        super().__init__(root)

    @contextlib.contextmanager
    def tx(self):
        check = self.guard.get()
        if check is None:
            raise PermissionError("no bound pilot write")
        with super().tx() as db:
            check(db)
            yield db
            check(db)

class PilotBackend:
    def __init__(self, root, token, *, integrated=True):
        if integrated is not True:
            raise PermissionError("guarded pilot requires integrated execution")
        self.integrated = integrated
        self._hash = session_hash(token)
        self.ledger = GuardedLedger(root)
        # Fail closed if an approved launcher has not created the grant schema.
        with self.ledger.connection() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mcp_pilot_grants'").fetchone() is None:
                raise PermissionError("pilot not provisioned")
            if not self._session_rows(db):
                raise PermissionError("pilot session unavailable")
        self.api = WorkflowAPI(self.ledger, self.authorize, integrated=integrated)

    def _fingerprint(self, goal):
        return digest({"definition":fixture(),"goal":goal,"mode":"integrated-fixture"})

    def _session_rows(self, db):
        rows=db.execute("""SELECT * FROM mcp_pilot_grants
             WHERE session_hash=? AND principal=? AND project=? AND revoked=0 AND expires>?
             ORDER BY request_key LIMIT 1001""",(self._hash,PRINCIPAL,PROJECT,time.time())).fetchall()
        if len(rows)>1000:
            raise PermissionError("pilot scope exceeds limit")
        d=fixture()
        return [r for r in rows if r["workflow_id"]==d["id"] and
                r["workflow_version"]==d["version"] and r["definition_digest"]==digest(d)
                and r["input_digest"]==digest({"goal":r["goal"]})
                and r["request_digest"]==self._fingerprint(r["goal"])]

    def require_session(self):
        with self.ledger.connection() as db:
            if not self._session_rows(db):
                raise PermissionError("pilot session unavailable")

    def list_owned(self):
        # Read grant and run in one snapshot; never list unrelated sessions.
        with self.ledger.connection() as db:
            db.execute("BEGIN")
            grants=self._session_rows(db)
            if not grants: raise PermissionError("pilot session unavailable")
            runs=[]; approved=[]
            for g in grants:
                key=g["request_key"]
                row=db.execute("SELECT id,state,created FROM runs WHERE principal=? AND project=? AND request_key=?",
                               (PRINCIPAL,PROJECT,key)).fetchone()
                if row is not None:
                    self._run_guard(row["id"])(db)
                    runs.append({"run_id":row["id"],"project":PROJECT,"state":row["state"],"created":row["created"]})
                else:
                    approved.append({"idempotency_key":key,"goal":g["goal"],"workflow_id":g["workflow_id"],
                                     "definition_digest":g["definition_digest"],"expires_at":g["expires"]})
            if not self._session_rows(db): raise PermissionError("pilot session unavailable")
            return {"runs":sorted(runs,key=lambda x:x.pop("created"),reverse=True),
                    "approved_submissions":approved}

    def lookup(self, key):
        if not isinstance(key,str) or KEY.fullmatch(key) is None:
            raise ValueError("invalid request key")
        with self.ledger.connection() as db:
            db.execute("BEGIN")
            self._grant(db,key)
            row=db.execute("SELECT id,state FROM runs WHERE principal=? AND project=? AND request_key=?",
                           (PRINCIPAL,PROJECT,key)).fetchone()
            if row is None:
                return None
            self._run_guard(row["id"])(db)
            return {"run_id":row["id"],"state":row["state"]}

    def authorize(self, principal, project, operation, target):
        # This callback is only a structural preflight. Authority is checked
        # against the private database in every public backend method below.
        return (principal, project) == (PRINCIPAL, PROJECT) and operation in OPS

    def _scope(self, principal, project, operation, target):
        if not self.authorize(principal, project, operation, target):
            raise PermissionError("pilot operation unavailable")

    def _grant(self, db, key):
        row = db.execute("SELECT * FROM mcp_pilot_grants WHERE request_key=? AND session_hash=? AND principal=? AND project=? AND revoked=0 AND expires>?",
                         (key, self._hash, PRINCIPAL, PROJECT, time.time())).fetchone()
        if row is None:
            raise PermissionError("pilot grant unavailable")
        definition = fixture()
        if (row["workflow_id"],row["workflow_version"],row["definition_digest"]) != (
                definition["id"],definition["version"],digest(definition)) or row["request_digest"]!=self._fingerprint(row["goal"]) or row["input_digest"]!=digest({"goal":row["goal"]}):
            raise PermissionError("pilot workflow unavailable")
        return row

    def _submission_guard(self, req):
        fingerprint = validate_request(req, integrated=self.integrated)
        def check(db):
            grant = self._grant(db, req["idempotency_key"])
            if (grant["input_digest"],grant["request_digest"]) != (req["input_digest"],fingerprint):
                raise PermissionError("pilot input not approved")
        return check

    def _run_guard(self, run):
        def check(db):
            row = self.ledger.scoped(db, run, PRINCIPAL, PROJECT)
            grant = self._grant(db, row["request_key"])
            definition = json.loads(row["definition"])
            if (row["definition_digest"], digest(definition), definition["version"],
                digest({"goal": row["goal"]}), row["request_digest"],
                self._fingerprint(row["goal"])) != (
                grant["definition_digest"],grant["definition_digest"],grant["workflow_version"],
                grant["input_digest"],grant["request_digest"],grant["request_digest"]):
                raise PermissionError("run binding invalid")
            linked=db.execute("SELECT 1 FROM integration_links WHERE run_id=?",(run,)).fetchone() is not None
            if linked != self.integrated:
                raise PermissionError("run mode mismatch")
        return check

    def _write(self, check, action):
        context = self.ledger.guard.set(check)
        try:
            return action()
        finally:
            self.ledger.guard.reset(context)

    def _read(self, check, action):
        # Hold SQLite's writer reservation while A8 reads its own snapshot.
        # Grant revocations cannot interleave between validation and the read.
        with self.ledger.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                check(db)
                result = action()
                check(db)
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise

    def submit(self, principal, project, req):
        self._scope(principal, project, "submit", None)
        # Freeze validated JSON so a trusted caller cannot mutate it mid-call.
        req = json.loads(json.dumps(req, allow_nan=False))
        check = self._submission_guard(req)
        native = {k: req[k] for k in ("workflow_id","definition_digest","idempotency_key","inputs")}
        return self._write(check, lambda: self.api.submit(principal, project, native))

    def status(self, principal, project, run):
        self._scope(principal, project, "status", run)
        return self._read(self._run_guard(run), lambda: self.api.status(principal, project, run))

    def events(self, principal, project, run, after, limit):
        self._scope(principal, project, "events", run)
        return self._read(self._run_guard(run), lambda: self.api.events(principal, project, run, after, limit))

    def artifacts(self, principal, project, run, after, limit):
        self._scope(principal, project, "artifacts", run)
        return self._read(self._run_guard(run), lambda: self.api.artifacts(principal, project, run, after, limit))

    def cancel(self, principal, project, run):
        self._scope(principal, project, "cancel", run)
        return self._write(self._run_guard(run), lambda: self.api.cancel(principal, project, run))
