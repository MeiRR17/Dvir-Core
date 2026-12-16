"""A2 candidate: local trusted adapter over the existing Gateway jobs API.

Not a public API, not a scheduler, no independent provider launch. All caller
authorization remains with A0/A4. The ledger never stores prompt text.
"""
import hashlib
import json
import os
import sqlite3
import stat
import time
import uuid
from pathlib import Path
from contextlib import contextmanager

ACTIVE = {"dispatching", "submitted", "queued", "running", "cancel_requested", "outcome_unknown"}
TERMINAL = {"completed", "completed_model_unverified", "failed", "blocked", "cancelled"}

def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

class ExistingGateway:
    """Local composition only. Existing jobs repeats admission under provider lock."""
    def __init__(self, runtime, jobs, dispatch_authorize=None):
        self.runtime, self.jobs = runtime, jobs
        # Local trusted controller must bind A6/A9 to the exact request.
        # The old MCP path is not a substitute for this gate.
        self.dispatch_authorize = dispatch_authorize
    def capabilities(self):
        return {"transport": "gateway-native-cli", "events": "observed_state_replay",
                "cancel": "cooperative", "resume": True, "project_execution": False,
                "app_server_turns": False}
    def readiness(self, provider):
        """Native observations only; no inference and no credential material."""
        r = self.runtime
        state = {"provider": provider, "subscription": False, "billing": False,
                 "quota": "unknown", "eligible": False}
        if provider != "codex" or provider not in r.MODEL or any(os.environ.get(k) for k in r.BAD_ENV):
            return state
        try:
            state["subscription"] = r.auth(provider).get("ok") is True
            # Require provider-specific official UI evidence, not old generic
            # owner flags or a zero credit balance by itself.
            state["billing"] = r.official_billing(provider) is True
            q = r.agent_usage(provider)
            if (q.get("auth") == "chatgpt" and q.get("plan") == "plus"
                and q.get("ordinary_usage_allowed") is True
                and q.get("credits_present") is False
                and q.get("quota_exhausted") is False
                and 0 <= time.time() - q["checked_at"] <= 60):
                state["quota"] = "available"
            state["eligible"] = (state["subscription"] and state["billing"] and state["quota"] == "available")
        except Exception:
            state["eligible"] = False
        return state
    def admission(self, provider):
        # The default is deny even if provider observations happen to be valid.
        return self.dispatch_authorize is not None and self.readiness(provider)["eligible"]
    def model(self, provider):
        return self.runtime.MODEL[provider]
    def submit(self, provider, prompt, reason, scope, effort, previous):
        exact_request = {"provider": provider, "model": self.model(provider), "scope": scope,
                         "effort": effort, "previous_task": previous,
                         "request_digest": digest(prompt, reason, scope, effort, previous)}
        # Resolve the same existing A6 gate before account probes/reservation.
        # The resolver remains fail-closed until commissioned.
        self.runtime.require_native_execution("prepare",exact_request,None)
        if not self.admission(provider):
            raise PermissionError("native subscription admission denied")
        if self.dispatch_authorize(exact_request) is not True:
            raise PermissionError("exact controller approval required")
        return self.jobs.agent_submit(provider, prompt, reason, scope, effort, previous)
    def status(self, task):
        return self.jobs.agent_task_status(task)
    def cancel(self, task):
        return self.jobs.agent_cancel(task)
    def output(self, task, offset):
        return self.jobs.agent_task_output(task, offset)

class RuntimeAdapter:
    def __init__(self, root, backend):
        self.root, self.backend = Path(root), backend
        self.root.mkdir(mode=0o700, parents=False, exist_ok=True)
        s = self.root.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise PermissionError("private ledger directory required")
        self.path = self.root / "sessions.sqlite3"
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            s = os.fstat(fd)
            if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
                raise PermissionError("private ledger file required")
        finally:
            os.close(fd)
        with self.tx() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS sessions
              (id TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
               scope TEXT NOT NULL, effort TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS turns
              (id TEXT PRIMARY KEY, session TEXT NOT NULL, idem TEXT NOT NULL,
               digest TEXT NOT NULL, status TEXT NOT NULL, task TEXT UNIQUE,
               native_session TEXT, UNIQUE(session,idem), FOREIGN KEY(session) REFERENCES sessions(id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS events
              (seq INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL,
               turn TEXT, state TEXT NOT NULL, at REAL NOT NULL)""")
    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
    @staticmethod
    def event(db, session, turn, state):
        db.execute("INSERT INTO events(session,turn,state,at) VALUES(?,?,?,?)",
                   (session,turn,state,time.time()))
    @staticmethod
    def session(db, sid):
        row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if row is None: raise ValueError("unknown owned session")
        return dict(row)
    @staticmethod
    def latest(db, sid):
        row = db.execute("SELECT * FROM turns WHERE session=? ORDER BY rowid DESC LIMIT 1", (sid,)).fetchone()
        return dict(row) if row else None
    def capabilities(self):
        return self.backend.capabilities()
    def create_session(self, provider, scope="synthetic", effort="high"):
        if provider not in {"codex", "claude"} or scope not in {"synthetic", "public"}:
            raise ValueError("unsupported provider or scope")
        if effort not in {"low","medium","high","xhigh"}:
            raise ValueError("unsupported effort")
        sid = str(uuid.uuid4())
        with self.tx() as db:
            db.execute("INSERT INTO sessions(id,provider,model,scope,effort) VALUES(?,?,?,?,?)",
                       (sid,provider,self.backend.model(provider),scope,effort))
            self.event(db,sid,None,"created")
        return sid
    def list_sessions(self):
        with self.tx() as db:
            return [dict(row) for row in db.execute("SELECT * FROM sessions ORDER BY rowid")]
    def start_turn(self, sid, prompt, reason, idem, *, resume=False):
        if not all(isinstance(x,str) and x.strip() for x in (prompt,reason,idem)) or len(prompt)>24000 or len(reason)>1000 or len(idem)>128:
            raise ValueError("bounded prompt, reason and idempotency key required")
        fingerprint = digest(prompt, reason, resume)
        with self.tx() as db:
            s = self.session(db,sid)
            old = db.execute("SELECT * FROM turns WHERE session=? AND idem=?",(sid,idem)).fetchone()
            if old:
                if old["digest"] != fingerprint: raise ValueError("idempotency conflict")
                return dict(old)
            if s["closed"]: raise ValueError("session closed")
            prev = self.latest(db,sid)
            if prev and prev["status"] in ACTIVE: raise ValueError("reconcile active or uncertain turn first")
            if bool(prev) != bool(resume): raise ValueError("explicit resume required")
            if prev and (prev["status"] != "completed" or not prev["native_session"]):
                raise ValueError("verified prior session required; no silent restart")
            if self.backend.model(s["provider"]) != s["model"]:
                raise ValueError("model changed; no fallback")
            if not self.backend.admission(s["provider"]):
                raise PermissionError("subscription/billing admission blocked")
            tid = str(uuid.uuid4())
            db.execute("INSERT INTO turns(id,session,idem,digest,status) VALUES(?,?,?,?,?)",
                       (tid,sid,idem,fingerprint,"dispatching"))
            self.event(db,sid,tid,"dispatching")
        # Durable intent first. Crash/ambiguous submit never triggers automatic retry.
        try:
            result = self.backend.submit(s["provider"],prompt,reason,s["scope"],s["effort"],prev["task"] if prev else None)
            task = str(uuid.UUID(result["task_id"]))
            if result.get("provider") != s["provider"]: raise ValueError("provider mismatch")
        except Exception:
            with self.tx() as db:
                db.execute("UPDATE turns SET status='outcome_unknown' WHERE id=?",(tid,))
                self.event(db,sid,tid,"outcome_unknown")
            raise
        with self.tx() as db:
            db.execute("UPDATE turns SET task=?,status='submitted' WHERE id=?",(task,tid))
            self.event(db,sid,tid,"submitted")
            return self.latest(db,sid)
    def resume(self,sid,prompt,reason,idem):
        return self.start_turn(sid,prompt,reason,idem,resume=True)
    def reconcile(self,sid):
        with self.tx() as db:
            s = self.session(db,sid)
            t = self.latest(db,sid)
            if not t: return {"session":s,"turn":None}
            if not t["task"]:
                # A concurrent submit may still be awaiting acknowledgment.
                # After the grace window, only reconciliation is permitted.
                if t["status"]=="dispatching":
                    stamp=db.execute("SELECT MAX(at) FROM events WHERE turn=?",(t["id"],)).fetchone()[0]
                    if stamp is None or time.time()-stamp>60:
                        db.execute("UPDATE turns SET status='outcome_unknown' WHERE id=?",(t["id"],))
                        self.event(db,sid,t["id"],"outcome_unknown")
                return {"session":s,"turn":self.latest(db,sid)}
            if t["status"] in TERMINAL:
                return {"session":s,"turn":t}
            try:
                raw = self.backend.status(t["task"])
                if (raw.get("task_id"),raw.get("provider"),raw.get("scope"),raw.get("requested_model")) != (t["task"],s["provider"],s["scope"],s["model"]):
                    raise ValueError("task identity mismatch")
                state = raw["status"]
                if state not in ACTIVE | TERMINAL: raise ValueError("unknown state")
                if state in {"queued","running"}:
                    if raw.get("cancellation_requested"): state = "cancel_requested"
                    elif (raw.get("activity_observation") or {}).get("state") in {"recovery_review_required","overdue_unconfirmed","unconfirmed"}:
                        state = "outcome_unknown"
                native = raw.get("session_id")
                if state == "completed":
                    native = str(uuid.UUID(native))
                    if raw.get("observed_models") != [s["model"]]:
                        raise ValueError("model identity unverified")
                    previous = db.execute("SELECT native_session FROM turns WHERE session=? AND id!=? AND status='completed' ORDER BY rowid DESC LIMIT 1",(sid,t["id"])).fetchone()
                    if previous and previous[0] != native: raise ValueError("provider session changed")
            except Exception:
                state,native = "outcome_unknown",None
            if state != t["status"] or native != t["native_session"]:
                db.execute("UPDATE turns SET status=?,native_session=? WHERE id=?",(state,native,t["id"]))
                self.event(db,sid,t["id"],state)
            return {"session":s,"turn":self.latest(db,sid)}
    status = reconcile
    def events(self,sid,cursor=0):
        if type(cursor) is not int or cursor<0: raise ValueError("invalid cursor")
        with self.tx() as db:
            self.session(db,sid)
            rows = [dict(r) for r in db.execute("SELECT * FROM events WHERE session=? AND seq>? ORDER BY seq LIMIT 200",(sid,cursor))]
            return {"events":rows,"next_cursor":rows[-1]["seq"] if rows else cursor}
    def cancel(self,sid):
        with self.tx() as db:
            self.session(db,sid)
            t = self.latest(db,sid)
            if not t or not t["task"] or t["status"] not in ACTIVE:
                raise ValueError("no known active task")
            result = self.backend.cancel(t["task"])
            if result.get("status") == "cancellation_requested":
                db.execute("UPDATE turns SET status='cancel_requested' WHERE id=?",(t["id"],))
                self.event(db,sid,t["id"],"cancel_requested")
            return result
    def output(self,sid,offset=0):
        if type(offset) is not int or offset<0: raise ValueError("invalid offset")
        with self.tx() as db:
            self.session(db,sid)
            t = self.latest(db,sid)
            if not t or not t["task"]: raise ValueError("no known task")
            return self.backend.output(t["task"],offset)
    def close(self,sid):
        with self.tx() as db:
            s=self.session(db,sid);t=self.latest(db,sid)
            if t and t["status"] in ACTIVE: raise ValueError("unresolved active turn")
            if not s["closed"]:
                db.execute("UPDATE sessions SET closed=1 WHERE id=?",(sid,))
                self.event(db,sid,None,"closed")

def ready_nodes(nodes, completed):
    """Pure validated DAG preview, never launches or assigns workers."""
    if not isinstance(nodes,dict) or not nodes: raise ValueError("nonempty graph required")
    if not set(completed)<=set(nodes): raise ValueError("unknown completed node")
    visiting=set();visited=set()
    def visit(n):
        if n in visiting: raise ValueError("dependency cycle")
        if n in visited:return
        visiting.add(n)
        deps=nodes[n]
        if not isinstance(deps,(list,tuple)) or len(set(deps))!=len(deps): raise ValueError("invalid dependencies")
        for d in deps:
            if d not in nodes: raise ValueError("missing dependency")
            visit(d)
        visiting.remove(n);visited.add(n)
    for n in nodes:visit(n)
    done=set(completed)
    if any(not set(nodes[n])<=done for n in done): raise ValueError("inconsistent completion")
    return sorted(n for n,deps in nodes.items() if n not in done and set(deps)<=done)
