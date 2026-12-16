"""C003 canonical admission ports. Trusted local composition only, no HTTP or inference here.

A8 calls the in-transaction functions on its canonical Ledger connection before
Popen and after independent terminal verification. A2 uses NativeGate with its
ExistingGateway. A4 owns authenticated grants, A3 owns process quiescence.
"""
import json
import sqlite3
import re
import time
import uuid
from pathlib import Path
from dashboard.resource_admission import SharedAdmission, AdmissionDenied, ResourceBusy, FIXTURE_DIGEST
from dashboard.resource_intelligence import VERSION, alias, fresh, numeric, DISK_RESERVE, HOST_TTL, route
from workflows.contract import digest
from workflows.ledger import event

HEX = re.compile(r"[a-f0-9]{32}")
TERMINAL = {"succeeded","failed","canceled","paused"}
NATIVE_TERMINAL = {"completed","completed_model_unverified","failed","blocked","cancelled"}

def _uuid(x):
    try:return isinstance(x,str) and str(uuid.UUID(x))==x
    except (ValueError,TypeError,AttributeError):return False

def _tx(db,path):
    if not db.in_transaction:raise AdmissionDenied("canonical write transaction required")
    p=next((r[2] for r in db.execute("PRAGMA database_list") if r[1]=="main"),"")
    if not p or Path(p).resolve()!=Path(path).resolve():
        raise AdmissionDenied("different resource ledger")

def _schema(db):
    # DDL, reservation and run binding use the caller's single transaction.
    db.execute("CREATE TABLE IF NOT EXISTS leases (task TEXT PRIMARY KEY, lease TEXT UNIQUE, worker TEXT, provider TEXT, state TEXT)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_active ON leases(state) WHERE state='reserved'")
    db.execute("""CREATE TABLE IF NOT EXISTS resource_run_bindings(
        task TEXT PRIMARY KEY REFERENCES leases(task), run TEXT NOT NULL UNIQUE,
        fence TEXT NOT NULL, engine TEXT NOT NULL, request_digest TEXT NOT NULL,
        definition_digest TEXT NOT NULL, worker TEXT NOT NULL, provider TEXT NOT NULL,
        lease TEXT NOT NULL UNIQUE, native_task TEXT UNIQUE, turn TEXT,
        state TEXT NOT NULL CHECK(state IN ('reserved','dispatching','submitted','unknown','released')))""")
    db.execute("""CREATE TABLE IF NOT EXISTS canonical_terminal_receipts(
        task TEXT PRIMARY KEY, lease TEXT UNIQUE NOT NULL, run TEXT NOT NULL,
        fence TEXT NOT NULL, engine TEXT NOT NULL, terminal_state TEXT NOT NULL,
        verified_at REAL NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS canonical_release_guard
        BEFORE UPDATE OF state ON leases
        WHEN OLD.state='reserved' AND NEW.state<>'reserved'
        AND EXISTS(SELECT 1 FROM resource_run_bindings b WHERE b.lease=OLD.lease)
        AND NOT EXISTS(SELECT 1 FROM canonical_terminal_receipts t
            JOIN resource_run_bindings b ON b.task=t.task AND b.lease=t.lease
            AND b.run=t.run AND b.fence=t.fence AND b.engine=t.engine
            WHERE t.lease=OLD.lease)
        BEGIN SELECT RAISE(ABORT,'independent canonical terminal receipt required'); END""")

def _canonical(db,run,fence,engine,*,execution=True):
    if not _uuid(run) or not isinstance(fence,str) or not HEX.fullmatch(fence) or not isinstance(engine,str) or not HEX.fullmatch(engine):
        raise AdmissionDenied("invalid run fence")
    row=db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
    if row is None or row["token"]!=fence or row["engine_ref"]!=engine:
        raise AdmissionDenied("stale run fence")
    if execution and (row["state"]!="running" or time.time()>=row["deadline"]):
        raise AdmissionDenied("run not executable")
    return row

def _pilot_grant(db,row):
    # A4 exact integrated grant; no inference of authorization from fixture ID.
    try:
        g=db.execute("""SELECT 1 FROM mcp_pilot_grants WHERE request_key=? AND principal=?
             AND project=? AND definition_digest=? AND request_digest=? AND goal=?
             AND definition_json=? AND revoked=0 AND expires>?""",
             (row["request_key"],row["principal"],row["project"],row["definition_digest"],
              row["request_digest"],row["goal"],row["definition"],time.time())).fetchone()
        return g is not None
    except Exception:return False

def _worker(registry,worker,now):
    if registry.get("schema_version")!=VERSION:raise AdmissionDenied("registry unknown")
    found=[w for w in registry.get("workers",[]) if w.get("id")==worker]
    if len(found)!=1:raise AdmissionDenied("worker unknown")
    w=found[0]
    if (w.get("authorized") is not True or w.get("available") is not True
        or not fresh(w.get("observed_at"),now,HOST_TTL)
        or "fixture" not in w.get("capabilities",[]) or "synthetic" not in w.get("data_classes",[])
        or not numeric(w.get("disk_free_bytes"),DISK_RESERVE)
        or not numeric(w.get("memory_free_percent"),15,100)
        or not numeric(w.get("cpu_busy_percent"),0,95)):
        raise AdmissionDenied("fixture worker unavailable")
    return w

class CanonicalAdmission(SharedAdmission):
    """A6 extension of the existing gate; no second scheduler or resource DB."""
    def reserve_fixture_in_transaction(self,db,run,fence,engine,worker):
        _tx(db,self.path)
        row=_canonical(db,run,fence,engine)
        link=db.execute("SELECT * FROM integration_links WHERE run_id=?",(run,)).fetchone()
        if (not link or row["project"]!="fixture" or row["definition_digest"]!=FIXTURE_DIGEST
            or link["stop_requested"] or link["phase"]!="new" or link["lease_id"] is not None
            or not _pilot_grant(db,row)):
            raise AdmissionDenied("exact pilot grant required")
        task=link["task_id"]
        context={"project":row["project"],"worker":worker,"definition_digest":row["definition_digest"],
                 "run_id":run,"task_id":task,"request_digest":row["request_digest"],"fence":fence,"engine_ref":engine}
        self._check("fixture_dispatch",context)
        _worker(self.registry(),worker,time.time())
        _schema(db)
        if db.execute("SELECT 1 FROM leases WHERE task=?",(task,)).fetchone():
            raise AdmissionDenied("duplicate canonical task")
        if db.execute("SELECT 1 FROM leases WHERE state='reserved'").fetchone():
            raise ResourceBusy("canonical resource busy")
        lease=uuid.uuid4().hex
        db.execute("INSERT INTO leases VALUES(?,?,?,?,'reserved')",(task,lease,worker,"fixture"))
        db.execute("INSERT INTO resource_run_bindings VALUES(?,?,?,?,?,?,?,?,?,NULL,NULL,'reserved')",
                   (task,run,fence,engine,row["request_digest"],row["definition_digest"],worker,"fixture",lease))
        db.execute("UPDATE integration_links SET lease_id=?,release_state='reserved',resource_contract='a6-canonical-v1' WHERE run_id=?",(lease,run))
        event(db,run,"resource_reserved",{"task_id":task,"worker":worker,"resource_contract":"a6-canonical-v1","engine_ref":engine})
        return {"task":task,"lease":lease,"worker":worker,"provider":"fixture","status":"reserved"}

    def assert_fixture_in_transaction(self,db,run,fence,engine):
        _tx(db,self.path)
        row=_canonical(db,run,fence,engine)
        b=db.execute("""SELECT b.* FROM resource_run_bindings b JOIN leases l ON l.task=b.task
            AND l.lease=b.lease AND l.worker=b.worker AND l.provider=b.provider
            WHERE b.run=? AND l.state='reserved'""",(run,)).fetchone()
        link=db.execute("SELECT * FROM integration_links WHERE run_id=?",(run,)).fetchone()
        if (not b or not link or b["fence"]!=fence or b["engine"]!=engine or b["provider"]!="fixture"
            or b["request_digest"]!=row["request_digest"] or b["definition_digest"]!=row["definition_digest"]
            or b["task"]!=link["task_id"] or b["lease"]!=link["lease_id"] or link["stop_requested"]
            or not _pilot_grant(db,row)):
            raise AdmissionDenied("lease or authority revoked")
        _worker(self.registry(),b["worker"],time.time())
        self._check("fixture_dispatch",{"project":row["project"],"worker":b["worker"],
            "definition_digest":row["definition_digest"],"run_id":run,"task_id":b["task"],
            "request_digest":row["request_digest"],"fence":fence,"engine_ref":engine})
        return dict(b)

    def settle_fixture_in_transaction(self,db,run,fence,engine,verify):
        _tx(db,self.path)
        # Called while fence is retained, after child exit; A8 writes final state
        # and releases in one transaction. Revoked execution cannot block stop.
        row=_canonical(db,run,fence,engine,execution=False)
        b=db.execute("SELECT * FROM resource_run_bindings WHERE run=?",(run,)).fetchone()
        link=db.execute("SELECT * FROM integration_links WHERE run_id=?",(run,)).fetchone()
        if (not b or not link or b["fence"]!=fence or b["engine"]!=engine or b["provider"]!="fixture"
            or b["lease"]!=link["lease_id"] or b["task"]!=link["task_id"]
            or row["state"] not in TERMINAL or b["state"]=="released"):
            return False
        # No active synthetic task, no unknown acknowledgment. A3/A8 must
        # independently establish actual engine/owned child quiescence.
        syn=db.execute("SELECT state FROM synthetic_tasks WHERE task_id=? AND run_id=?",(b["task"],run)).fetchone()
        if syn is not None and syn[0] not in NATIVE_TERMINAL:return False
        if link["phase"] in ("unknown","admission_started","session_creating","session_ready","submitted"):
            return False
        if row["state"]=="succeeded" and (link["phase"]!="completed" or syn is None or syn[0]!="completed"):return False
        if not db.execute("SELECT 1 FROM leases WHERE task=? AND lease=? AND worker=? AND provider='fixture' AND state='reserved'",
                          (b["task"],b["lease"],b["worker"])).fetchone():return False
        if verify({**dict(b),"terminal_state":row["state"]}) is not True:return False
        _schema(db)
        db.execute("INSERT INTO canonical_terminal_receipts VALUES(?,?,?,?,?,?,?)",
                   (b["task"],b["lease"],run,fence,engine,row["state"],time.time()))
        changed=db.execute("UPDATE leases SET state='released' WHERE task=? AND lease=? AND state='reserved'",
                           (b["task"],b["lease"])).rowcount
        if changed!=1:raise AdmissionDenied("canonical settlement lost reservation")
        db.execute("UPDATE resource_run_bindings SET state='released' WHERE task=?",(b["task"],))
        db.execute("UPDATE integration_links SET release_state='released' WHERE run_id=?",(run,))
        event(db,run,"resource_released",{"task_id":b["task"],"terminal_state":row["state"],"engine_ref":engine})
        return True

class NativeGate:
    """One exact native attempt. ExistingGateway uses this as dispatch_authorize.

    A2 supplies its already-durable turn intent; no native task can be released
    without a durable receipt and independent owned-process quiescence.
    """
    def __init__(self,gate,task,context,exact_request,authorize,official_billing,verify_quiescence):
        self.gate,self.task=gate,dict(task)
        self.context,self.request=dict(context),dict(exact_request)
        self.authorize,self.official_billing,self.verify_quiescence=authorize,official_billing,verify_quiescence
        self._supervisor_bound=False
        c=self.context
        if (c.get("provider")!="codex" or self.request.get("provider")!="codex"
            or self.request.get("scope")!=c.get("scope") or self.request.get("model")!=c.get("model")
            or not alias(self.task.get("id")) or self.task.get("project")!=c.get("project")
            or self.task.get("data_class")!=c.get("scope") or self.task.get("capability")!="coding"
            or not all(_uuid(c.get(k)) for k in ("run_id","session_id","turn_id","device_id"))
            or not isinstance(c.get("fence"),str) or not HEX.fullmatch(c["fence"])
            or not isinstance(self.request.get("request_digest"),str)
            or not re.fullmatch(r"[a-f0-9]{64}",self.request["request_digest"])):
            raise AdmissionDenied("native binding mismatch")

    def _router(self):
        from dashboard.resource_intelligence import Router
        return Router(self.gate.path)

    def _identity(self):
        return digest({"context":self.context,"request":self.request,"task":self.task})

    @staticmethod
    def _native_schema(db):
        db.execute("""CREATE TABLE IF NOT EXISTS resource_native_receipts(
            task TEXT PRIMARY KEY, lease TEXT UNIQUE NOT NULL, identity TEXT NOT NULL,
            session TEXT NOT NULL, turn TEXT NOT NULL UNIQUE, native_task TEXT UNIQUE)""")
        db.execute("""CREATE TABLE IF NOT EXISTS native_launch_claims(
            task TEXT PRIMARY KEY REFERENCES resource_native_receipts(task),
            lease TEXT UNIQUE NOT NULL, identity TEXT NOT NULL, expires REAL NOT NULL,
            native_task TEXT UNIQUE, phase TEXT NOT NULL CHECK(phase IN
            ('reserved','launch_claimed','worker_claimed','provider_claimed','settled')))""")
        db.execute("""CREATE TABLE IF NOT EXISTS native_terminal_receipts(
            task TEXT PRIMARY KEY, lease TEXT UNIQUE NOT NULL, identity TEXT NOT NULL,
            native_task TEXT NOT NULL, terminal_state TEXT NOT NULL, verified_at REAL NOT NULL)""")
        # Defense in depth against accidental direct release on the shared ledger.
        # Same-UID malicious code with raw DB write access is outside this boundary.
        db.execute("""CREATE TRIGGER IF NOT EXISTS native_release_guard
            BEFORE UPDATE OF state ON leases
            WHEN OLD.state='reserved' AND NEW.state<>'reserved'
            AND EXISTS(SELECT 1 FROM resource_native_receipts n WHERE n.lease=OLD.lease)
            AND NOT EXISTS(SELECT 1 FROM native_terminal_receipts t
                JOIN resource_native_receipts n ON n.task=t.task AND n.lease=t.lease
                AND n.identity=t.identity AND n.native_task=t.native_task
                WHERE t.lease=OLD.lease)
            BEGIN SELECT RAISE(ABORT,'independent native terminal receipt required'); END""")

    def _eligibility(self,request):
        if (request!=self.request or self.authorize("native_dispatch",{**self.context,"request":self.request}) is not True
            or self.official_billing("codex") is not True):
            raise AdmissionDenied("exact current native grant required")
        return self.gate.native_candidates(self.task,self.context)

    def __call__(self,request):
        # Atomically create both reservation and dispatch intent. No boolean
        # returned here is a worker credential or permission to launch alone.
        try:registry,usage,now=self._eligibility(request)
        except AdmissionDenied:return False
        r=self._router()
        try:
            r.db.execute("BEGIN IMMEDIATE")
            self._native_schema(r.db)
            decision=route(self.task,registry,usage,time.time())
            if decision.get("status")!="eligible" or r.db.execute(
                "SELECT 1 FROM leases WHERE task=? OR state='reserved'",(self.task["id"],)).fetchone():
                r.db.rollback();return False
            lease=uuid.uuid4().hex
            r.db.execute("INSERT INTO leases VALUES(?,?,?,?,'reserved')",
                         (self.task["id"],lease,decision["worker"],decision["provider"]))
            r.db.execute("INSERT INTO resource_native_receipts VALUES(?,?,?,?,?,NULL)",
                         (self.task["id"],lease,self._identity(),self.context["session_id"],self.context["turn_id"]))
            r.db.execute("INSERT INTO native_launch_claims VALUES(?,?,?,?,NULL,'reserved')",
                         (self.task["id"],lease,self._identity(),now+60))
            r.db.commit();return True
        except BaseException:
            r.db.rollback();raise
        finally:r.close()

    def prepare(self,request,native_task=None):
        """Read-only trusted controller check before queue or worker preflight.
        No reservation is allocated here. A2 still calls the atomic reserve and
        each one-use claim at the actual boundaries.
        """
        if native_task is not None and not _uuid(native_task):return False
        try:registry,usage,_=self._eligibility(request)
        except AdmissionDenied:return False
        r=self._router()
        try:
            if route(self.task,registry,usage,time.time()).get("status")!="eligible":return False
            if native_task is None:
                return r.db.execute("SELECT 1 FROM leases WHERE task=? OR state='reserved'",
                                    (self.task["id"],)).fetchone() is None
            rec=r.db.execute("""SELECT 1 FROM native_launch_claims c
                JOIN resource_native_receipts n ON n.task=c.task AND n.lease=c.lease AND n.identity=c.identity
                JOIN leases l ON l.task=c.task AND l.lease=c.lease
                WHERE c.task=? AND c.identity=? AND c.native_task=? AND c.phase='worker_claimed'
                 AND c.expires>? AND l.state='reserved' AND l.provider='codex' AND l.worker=?""",
                (self.task["id"],self._identity(),native_task,time.time(),self.context["worker"])).fetchone()
            return rec is not None
        except sqlite3.Error:return False
        finally:r.close()

    def terminal_binding(self,native_task):
        """Resolve immutable A3 binding from the claimed provider launch.
        A caller cannot choose a lease or worker, even before native ack.
        """
        if not _uuid(native_task):raise AdmissionDenied("invalid native task")
        r=self._router()
        try:
            rec=r.db.execute("""SELECT l.lease,l.worker FROM native_launch_claims c
                JOIN resource_native_receipts n ON n.task=c.task AND n.lease=c.lease AND n.identity=c.identity
                JOIN leases l ON l.task=c.task AND l.lease=c.lease
                WHERE c.task=? AND c.identity=? AND c.native_task=? AND c.phase='provider_claimed'
                 AND l.state='reserved' AND l.provider='codex' AND l.worker=?
                 AND (n.native_task IS NULL OR n.native_task=c.native_task)""",
                (self.task["id"],self._identity(),native_task,self.context["worker"])).fetchone()
            if rec is None:raise AdmissionDenied("claimed native execution missing")
            return {**self.context,"task":self.task["id"],"lease":rec[0],"worker":rec[1],
                    "provider":"codex","native_task":native_task,"turn":self.context["turn_id"]}
        except sqlite3.Error as exc:raise AdmissionDenied("native binding unavailable") from exc
        finally:r.close()

    def bind_terminal_verifier(self,native_task,owned_group,independent_containment):
        """Trusted supervisor only, immediately after approved provider Popen.
        The A3 verifier requires an owned live handle and independent whole-
        domain containment evidence. A lost handle after restart is unknown.
        """
        from workspaces.owned_process_tree import TerminalVerifier
        if self._supervisor_bound or not callable(independent_containment):
            raise AdmissionDenied("exact independent supervisor may be bound only once")
        self.verify_quiescence=TerminalVerifier(self.terminal_binding(native_task),owned_group,
                                                independent_containment,native=True)
        self._supervisor_bound=True
        return self.verify_quiescence

    def claim(self,stage,request,native_task):
        """Trusted composition only; re-resolve grant and lease at every boundary.

        Stage launch precedes worker Popen; worker precedes processing input;
        provider immediately precedes provider Popen. One transition each, never
        retry uncertain dispatch. The controller must reconstruct this gate from
        its fixed private configuration, not from arguments supplied by a job.
        """
        phases={"launch":("reserved","launch_claimed"),
                "worker":("launch_claimed","worker_claimed"),
                "provider":("worker_claimed","provider_claimed")}
        if stage not in phases or not _uuid(native_task):return False
        try:registry,usage,_=self._eligibility(request)
        except AdmissionDenied:return False
        r=self._router()
        try:
            r.db.execute("BEGIN IMMEDIATE")
            decision=route(self.task,registry,usage,time.time())
            if decision.get("status")!="eligible":
                r.db.rollback();return False
            old,new=phases[stage]
            rec=r.db.execute("""SELECT c.lease,c.native_task,c.phase,c.expires
                FROM native_launch_claims c JOIN resource_native_receipts n
                  ON n.task=c.task AND n.lease=c.lease AND n.identity=c.identity
                JOIN leases l ON l.task=c.task AND l.lease=c.lease
                WHERE c.task=? AND c.identity=? AND l.state='reserved'
                  AND l.worker=? AND l.provider='codex'""",
                (self.task["id"],self._identity(),self.context["worker"])).fetchone()
            if (rec is None or rec[2]!=old or not time.time()<rec[3]
                or (rec[1] is not None if stage=="launch" else rec[1]!=native_task)):
                r.db.rollback();return False
            r.db.execute("UPDATE native_launch_claims SET native_task=?,phase=? WHERE task=?",
                         (native_task,new,self.task["id"]))
            r.db.commit();return True
        except (ValueError,PermissionError,sqlite3.Error):
            r.db.rollback();return False
        finally:r.close()

    def bind_receipt(self,read_authoritative_turn):
        t=read_authoritative_turn()
        if (not isinstance(t,dict) or t.get("id")!=self.context["turn_id"]
            or t.get("session")!=self.context["session_id"] or not _uuid(t.get("task"))):return False
        r=self._router()
        try:
            r.db.execute("BEGIN IMMEDIATE")
            rec=r.db.execute("""SELECT n.lease,n.native_task FROM resource_native_receipts n
                JOIN leases l ON n.task=l.task AND n.lease=l.lease
                JOIN native_launch_claims c ON c.task=n.task AND c.lease=n.lease AND c.identity=n.identity
                WHERE n.task=? AND n.identity=? AND l.state='reserved'
                AND c.native_task=? AND c.phase IN ('launch_claimed','worker_claimed','provider_claimed')""",
                (self.task["id"],self._identity(),t["task"])).fetchone()
            if rec is None or rec[1] not in (None,t["task"]):
                r.db.rollback();return False
            r.db.execute("UPDATE resource_native_receipts SET native_task=? WHERE task=? AND identity=?",
                         (t["task"],self.task["id"],self._identity()))
            r.db.commit();return True
        except Exception:
            r.db.rollback();return False
        finally:r.close()

    def settle(self,read_authoritative_turn):
        t=read_authoritative_turn()
        if (not isinstance(t,dict) or t.get("status") not in NATIVE_TERMINAL
            or t.get("id")!=self.context["turn_id"] or t.get("session")!=self.context["session_id"]
            or not _uuid(t.get("task"))):return False
        if self.authorize("native_settle",self.context) is not True:return False
        r=self._router()
        try:
            r.db.execute("BEGIN IMMEDIATE")
            rec=r.db.execute("""SELECT n.lease,n.native_task,c.phase,l.worker
                FROM resource_native_receipts n JOIN native_launch_claims c
                 ON c.task=n.task AND c.lease=n.lease AND c.identity=n.identity
                JOIN leases l ON l.task=n.task AND l.lease=n.lease
                WHERE n.task=? AND n.identity=? AND n.native_task=c.native_task
                 AND l.state='reserved' AND l.provider='codex'""",
                (self.task["id"],self._identity())).fetchone()
            if rec is None or rec[1]!=t["task"] or rec[3]!=self.context["worker"] or rec[2] not in (
                "launch_claimed","worker_claimed","provider_claimed"):
                r.db.rollback();return False
            proof={**self.context,"task":self.task["id"],"lease":rec[0],"worker":rec[3],
                   "provider":"codex","native_task":t["task"],"turn":t["id"],"terminal_state":t["status"]}
            if self.verify_quiescence(proof) is not True:
                r.db.rollback();return False
            # Proof receipt and release commit atomically. No generic release.
            r.db.execute("INSERT INTO native_terminal_receipts VALUES(?,?,?,?,?,?)",
                         (self.task["id"],rec[0],self._identity(),t["task"],t["status"],time.time()))
            changed=r.db.execute("UPDATE leases SET state='released' WHERE task=? AND lease=? AND state='reserved'",
                                 (self.task["id"],rec[0])).rowcount
            if changed!=1:
                r.db.rollback();return False
            r.db.execute("UPDATE native_launch_claims SET phase='settled' WHERE task=?",(self.task["id"],))
            r.db.commit();return True
        except Exception:
            r.db.rollback();return False
        finally:r.close()
