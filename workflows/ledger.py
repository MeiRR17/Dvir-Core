"""Private, single-host SQLite execution projection and monotonic events."""
import contextlib
import json
import os
import pathlib
import re
import sqlite3
import time
import uuid
from .contract import canonical, digest, validate
from .library import fixture

TERMINAL = {"succeeded", "failed", "canceled"}
RUN_ID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z")
TOKEN = re.compile(r"[a-f0-9]{32}\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY, principal TEXT NOT NULL, project TEXT NOT NULL,
 request_key TEXT NOT NULL, request_digest TEXT NOT NULL, definition TEXT NOT NULL,
 definition_digest TEXT NOT NULL, goal TEXT NOT NULL, state TEXT NOT NULL,
 created REAL NOT NULL, deadline REAL NOT NULL, token TEXT, engine_ref TEXT,
 reason TEXT, UNIQUE(principal,project,request_key));
CREATE TABLE IF NOT EXISTS nodes(
 run_id TEXT NOT NULL REFERENCES runs(id), id TEXT NOT NULL,
 state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 output TEXT, output_digest TEXT, PRIMARY KEY(run_id,id));
CREATE TABLE IF NOT EXISTS events(
 run_id TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
 at REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(run_id,seq));
CREATE TABLE IF NOT EXISTS integration_links(
 run_id TEXT PRIMARY KEY REFERENCES runs(id), task_id TEXT UNIQUE NOT NULL,
 phase TEXT NOT NULL, session_id TEXT UNIQUE, turn_id TEXT UNIQUE, provider_task_id TEXT UNIQUE,
 lease_id TEXT UNIQUE, policy_digest TEXT, provider_state TEXT, provider_cursor INTEGER NOT NULL DEFAULT 0,
 result_digest TEXT, release_state TEXT, resource_contract TEXT, stop_requested INTEGER NOT NULL DEFAULT 0, fault TEXT CHECK(fault IS NULL OR fault='lost_ack'));
CREATE TABLE IF NOT EXISTS synthetic_tasks(
 task_id TEXT PRIMARY KEY, run_id TEXT UNIQUE NOT NULL REFERENCES runs(id),
 native_session TEXT NOT NULL, created REAL NOT NULL, state TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT,'events append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT,'events append-only'); END;
"""

def event(db, run, kind, payload):
    db.execute("INSERT INTO events SELECT ?,COALESCE(MAX(seq),0)+1,?,?,? FROM events WHERE run_id=?",
               (run, time.time(), kind, canonical(payload), run))

def guarded(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mcp_pilot_grants'").fetchone() is not None

def policy_denial(db, run):
    """Trusted local worker check, using the same exact grant as A4.

    Unguarded disposable regression fixtures remain separate. A pilot DB
    requires the integrated route and an unexpired exact immutable grant.
    """
    if not guarded(db):
        return None
    row=db.execute("""SELECT r.*,i.run_id AS integrated_run,i.stop_requested
        FROM runs r LEFT JOIN integration_links i ON i.run_id=r.id WHERE r.id=?""",(run,)).fetchone()
    if row is None or row["integrated_run"] is None or row["stop_requested"]:
        return "pilot stopped or not integrated"
    grant=db.execute("""SELECT 1 FROM mcp_pilot_grants WHERE request_key=?
        AND principal=? AND project=? AND definition_digest=? AND request_digest=?
        AND goal=? AND definition_json=? AND revoked=0 AND expires>?""",
        (row["request_key"],row["principal"],row["project"],row["definition_digest"],
         row["request_digest"],row["goal"],row["definition"],time.time()+.01)).fetchone()
    if not grant:
        return "pilot grant expired or revoked"
    try:
        d=json.loads(row["definition"])
        fp=digest({"definition":d,"goal":row["goal"],"mode":"integrated-fixture"})
        if digest(d)!=row["definition_digest"] or digest(d)!=digest(fixture()) or fp!=row["request_digest"]:
            return "pilot binding invalid"
    except (ValueError,TypeError,KeyError):
        return "pilot binding invalid"
    return None

def deny_pending(db):
    """Sweep invalid grants before leasing or crash recovery; never revive them."""
    if not guarded(db):
        return
    rows=db.execute("""SELECT r.id,r.state,r.token,i.phase FROM runs r
        LEFT JOIN integration_links i ON i.run_id=r.id
        WHERE r.state IN ('queued','paused','running','pause_requested','outcome_unknown','cancel_requested')""").fetchall()
    for r in rows:
        reason=policy_denial(db,r["id"])
        if not reason:
            continue
        if r["state"]=="outcome_unknown" and r["phase"]=="unknown":
            continue # retain unknown effect and reservation; no blind retry
        # A known active lease/agent needs independent stop, even if grant expired.
        needs_stop=r["phase"] not in (None,"new","denied","stopped") or r["token"] is not None
        target="cancel_requested" if needs_stop else "failed"
        if r["state"]!=target:
            db.execute("UPDATE runs SET state=?,reason=? WHERE id=?",(target,reason,r["id"]))
            if target=="failed":
                db.execute("UPDATE nodes SET state='interrupted' WHERE run_id=? AND state IN ('queued','retry_pending','running','outcome_unknown')",(r["id"],))
            event(db,r["id"],"policy_denied",{"state":target,"reason":reason})

class Ledger:
    def __init__(self, root):
        self.root = pathlib.Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = self.root.stat()
        if st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError("private owned state directory required")
        self.path = self.root / "state.sqlite3"
        if self.path.is_symlink():
            raise PermissionError("symlink state refused")
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        st = self.path.stat()
        if not self.path.is_file() or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError("private database required")
        with self.connection() as db:
            db.executescript(SCHEMA)
            db.commit()

    @contextlib.contextmanager
    def connection(self):
        db = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:
            yield db
        finally:
            db.close()

    @contextlib.contextmanager
    def tx(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def submit(self, principal, project, key, goal, definition, *, integrated=False):
        validate(definition)
        # C001 fixture allowlist, not production auth; caller-supplied IDs are not authentication.
        if principal != "fixture-owner" or project != "fixture" or digest(definition) != digest(fixture()):
            raise PermissionError("unqualified scope or workflow")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", key):
            raise ValueError("invalid request key")
        if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 2000:
            raise ValueError("invalid goal")
        if type(integrated) is not bool:
            raise ValueError("invalid fixture mode")
        # Preserve old fixture request identity; C002 mode is a distinct request.
        request = digest({"definition": definition, "goal": goal, **({"mode":"integrated-fixture"} if integrated else {})})
        with self.tx() as db:
            if guarded(db) and not integrated:
                raise PermissionError("guarded pilot requires integrated execution")
            old = db.execute("SELECT id,request_digest FROM runs WHERE principal=? AND project=? AND request_key=?",
                             (principal, project, key)).fetchone()
            if old:
                if old["request_digest"] != request:
                    raise ValueError("idempotency conflict")
                return old["id"]
            run = str(uuid.uuid4())
            now = time.time()
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (run, principal, project, key, request, canonical(definition), digest(definition),
                        goal, "queued", now, now+definition["limits"]["timeout_s"], None, None, None))
            db.executemany("INSERT INTO nodes(run_id,id,state) VALUES(?,?,'queued')",
                           [(run,n["id"]) for n in definition["nodes"]])
            if integrated:
                tid=str(uuid.uuid5(uuid.UUID(run),"execute"))
                db.execute("INSERT INTO integration_links(run_id,task_id,phase) VALUES(?,?,'new')",(run,tid))
            event(db,run,"submitted",{"definition_digest":digest(definition),"execution_mode":"integrated-fixture" if integrated else "fixture"})
            return run

    def scoped(self, db, run, principal, project):
        if not isinstance(run,str) or not RUN_ID.fullmatch(run):
            raise ValueError("invalid run ID")
        row = db.execute("SELECT * FROM runs WHERE id=? AND principal=? AND project=?",
                         (run,principal,project)).fetchone()
        if row is None:
            raise PermissionError("run unavailable")
        return row

    def state(self, run, principal="fixture-owner", project="fixture", after=0):
        if type(after) is not int or after < 0:
            raise ValueError("invalid event cursor")
        with self.connection() as db:
            db.execute("BEGIN")
            row = self.scoped(db,run,principal,project)
            nodes = [dict(n) for n in db.execute("SELECT id,state,attempts,output,output_digest FROM nodes WHERE run_id=? ORDER BY rowid",(run,))]
            for n in nodes:
                n["output"] = json.loads(n["output"]) if n["output"] is not None else None
            events = [dict(e) for e in db.execute("SELECT seq,at,kind,payload FROM events WHERE run_id=? AND seq>? ORDER BY seq",(run,after))]
            for e in events:
                e["payload"] = json.loads(e["payload"])
            last = db.execute("SELECT COALESCE(MAX(seq),0) FROM events WHERE run_id=?",(run,)).fetchone()[0]
            integration=db.execute("SELECT task_id,phase,session_id,turn_id,provider_task_id,policy_digest,provider_state,provider_cursor,result_digest,release_state,resource_contract FROM integration_links WHERE run_id=?",(run,)).fetchone()
            return dict(schema_version="1.0",run_id=run,project=row["project"],state=row["state"],
                        definition_id=json.loads(row["definition"])["id"],definition_version=json.loads(row["definition"])["version"],definition_digest=row["definition_digest"],engine_ref=row["engine_ref"],reason=row["reason"],
                        deadline=row["deadline"],nodes=nodes,events=events,last_event_sequence=last,
                        incremental_budget_usd=0,provider=None,execution_mode="integrated-fixture" if integration else "fixture",integration=dict(integration) if integration else None)

    def control(self, run, action, principal="fixture-owner", project="fixture"):
        with self.tx() as db:
            row = self.scoped(db,run,principal,project)
            state = row["state"]
            transitions = {("queued","pause"):"paused",("running","pause"):"pause_requested",
                           ("paused","resume"):"queued",("queued","cancel"):"canceled",
                           ("paused","cancel"):"canceled",("running","cancel"):"cancel_requested",
                           ("pause_requested","cancel"):"cancel_requested"}
            target = transitions.get((state,action))
            # A paused/requeued run can retain an acknowledged provider task.
            # Request cancellation rather than declaring terminal until settled.
            if action=="cancel" and state in ("queued","paused"):
                il=db.execute("SELECT phase,release_state FROM integration_links WHERE run_id=?",(run,)).fetchone()
                if il and il["phase"] not in ("new","denied","completed","stopped"):
                    target="cancel_requested"
            if target is None:
                raise ValueError("invalid control transition")
            db.execute("UPDATE runs SET state=? WHERE id=?",(target,run))
            event(db,run,"control",{"action":action,"state":target})
            return target

    def reconcile(self, db):
        # Called only by exclusive dispatcher. A stale child is fenced on every commit.
        # No external effects are admitted by C001, so pure uncommitted steps can be retried.
        rows = db.execute("SELECT id,state,token,deadline FROM runs WHERE token IS NOT NULL OR state='outcome_unknown'").fetchall()
        for row in rows:
            run = row["id"]
            resource=db.execute("SELECT resource_contract,release_state FROM integration_links WHERE run_id=?",(run,)).fetchone()
            if resource and resource["resource_contract"]=="a6-canonical-v1" and resource["release_state"]=="reserved":
                # No fence transfer without independent old-engine quiescence.
                # Keep the binding and reservation; state fences old children.
                if row["state"]!="outcome_unknown":
                    db.execute("UPDATE nodes SET state='outcome_unknown' WHERE run_id=? AND state='running'",(run,))
                    db.execute("UPDATE integration_links SET phase='unknown' WHERE run_id=?",(run,))
                    db.execute("UPDATE runs SET state='outcome_unknown',reason='old engine quiescence unverified' WHERE id=?",(run,))
                    event(db,run,"outcome_unknown",{"reason":"canonical lease requires old engine quiescence"})
                continue
            if policy_denial(db,run):
                continue # sweep/stop owns denied work; no replay
            db.execute("UPDATE nodes SET state='outcome_unknown' WHERE run_id=? AND state='running'",(run,))
            db.execute("UPDATE runs SET state='outcome_unknown',token=NULL,reason='dispatcher interrupted' WHERE id=?",(run,))
            if row["token"] is not None:
                event(db,run,"outcome_unknown",{"previous":row["state"]})
            exhausted = db.execute("SELECT id,attempts FROM nodes WHERE run_id=? AND state='outcome_unknown'",(run,)).fetchall()
            definition = json.loads(db.execute("SELECT definition FROM runs WHERE id=?",(run,)).fetchone()[0])
            qualified = digest(definition) == digest(fixture())
            limits = {n["id"]:n["max_attempts"] for n in definition["nodes"]}
            if not qualified:
                continue
            integration=db.execute("SELECT phase,release_state FROM integration_links WHERE run_id=?",(run,)).fetchone()
            safe = all(n["attempts"] < limits[n["id"]] for n in exhausted)
            if integration is not None:
                phase=integration["phase"]
                if phase in ("admission_started","session_creating","unknown"):
                    continue
                if (row["state"]=="cancel_requested" or not safe or time.time()>=row["deadline"]) and phase not in ("new","denied","completed","stopped"):
                    continue
            if row["state"]=="cancel_requested":
                target="canceled"
            elif not safe or time.time()>=row["deadline"]:
                target="failed"
            else:
                target="paused" if row["state"]=="pause_requested" else "queued"
            if target in ("failed","canceled"):
                db.execute("UPDATE nodes SET state='interrupted' WHERE run_id=? AND state='outcome_unknown'",(run,))
                db.execute("UPDATE runs SET state=?,reason=? WHERE id=?",(target,"fixture reconciliation; deadline or attempt limit" if target=="failed" else "fixture cancellation reconciled",run))
                event(db,run,"reconciled",{"state":target,"basis":"fixture atomic ledger; no external effect"})
                continue
            db.execute("UPDATE nodes SET state='retry_pending' WHERE run_id=? AND state='outcome_unknown'",(run,))
            db.execute("UPDATE runs SET state=?,reason=NULL WHERE id=?",(target,run))
            event(db,run,"reconciled",{"state":target,"basis":"fixture atomic ledger only; stale token fenced"})
