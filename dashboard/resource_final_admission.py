"""C003 canonical admission ports. Trusted local composition only, no HTTP or inference here.

A8 calls the in-transaction functions on its canonical Ledger connection before
Popen and after independent terminal verification. A2 uses NativeGate with its
ExistingGateway. A4 owns authenticated grants, A3 owns process quiescence.
"""
import json
import re
import time
import uuid
from pathlib import Path
from dashboard.resource_admission import SharedAdmission, AdmissionDenied, FIXTURE_DIGEST
from dashboard.resource_intelligence import VERSION, alias, fresh, numeric, DISK_RESERVE, HOST_TTL, route
from workflows.contract import digest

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
        if db.execute("SELECT 1 FROM leases WHERE task=? OR state='reserved'",(task,)).fetchone():
            raise AdmissionDenied("duplicate or busy resource")
        lease=uuid.uuid4().hex
        db.execute("INSERT INTO leases VALUES(?,?,?,?,'reserved')",(task,lease,worker,"fixture"))
        db.execute("INSERT INTO resource_run_bindings VALUES(?,?,?,?,?,?,?,?,?,NULL,NULL,'reserved')",
                   (task,run,fence,engine,row["request_digest"],row["definition_digest"],worker,"fixture",lease))
        db.execute("UPDATE integration_links SET lease_id=?,release_state='reserved',resource_contract='a6-canonical-v1' WHERE run_id=?",(lease,run))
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
        if verify({**dict(b),"terminal_state":row["state"]}) is not True:return False
        changed=db.execute("UPDATE leases SET state='released' WHERE task=? AND lease=? AND state='reserved'",
                           (b["task"],b["lease"])).rowcount
        if changed!=1:return False
        db.execute("UPDATE resource_run_bindings SET state='released' WHERE task=?",(b["task"],))
        db.execute("UPDATE integration_links SET release_state='released' WHERE run_id=?",(run,))
        return True

class NativeGate:
    """Adapter for ExistingGateway.dispatch_authorize, after A6 reservation.

    Every attempt has an exact request/lease binding supplied by trusted A2/A4.
    Independent A3 proof is mandatory for settlement; no terminal JSON shortcut.
    """
    def __init__(self,gate,task,context,exact_request,authorize,official_billing,verify_quiescence):
        self.gate,self.task=gate,dict(task)
        self.context,self.request=dict(context),dict(exact_request)
        self.authorize,self.official_billing,self.verify_quiescence=authorize,official_billing,verify_quiescence
        if (self.context.get("provider")!="codex" or self.request.get("provider")!="codex"
            or self.request.get("scope")!=self.context.get("scope") or self.request.get("model")!=self.context.get("model")
            or not alias(self.task.get("id")) or self.task.get("project")!=self.context.get("project")
            or not isinstance(self.request.get("request_digest"),str)
            or not re.fullmatch(r"[a-f0-9]{64}",self.request["request_digest"])):
            raise AdmissionDenied("native binding mismatch")

    def __call__(self,request):
        # Exact request checked before provider invocation; recheck account-side
        # billing, trusted authorization and native quota. Never buy credits.
        if (request!=self.request or self.authorize("native_dispatch",{**self.context,"request":self.request}) is not True
            or self.official_billing("codex") is not True):return False
        # The A2 owner must use this callback once at the final submit boundary,
        # not as a preview; repeating the same request cannot reserve twice.
        try:
            self.gate.reserve_agent(self.task,self.context)
            return True
        except AdmissionDenied:return False

    def settle(self,turn,read_authoritative_turn):
        # read_authoritative_turn is a trusted A2 callback, not a client payload.
        # Verify exact task/session/turn/lease against A2/A3 independently.
        if not isinstance(turn,dict) or turn.get("status") not in NATIVE_TERMINAL:return False
        if not _uuid(turn.get("id")) or not _uuid(turn.get("task")):return False
        if self.authorize("native_settle",self.context) is not True:return False
        observed=read_authoritative_turn()
        if observed!=turn:return False
        def verify(row):
            if row.get("worker")!=self.context["worker"] or row.get("provider")!="codex":return False
            return self.verify_quiescence({**self.context,**row,"native_task":turn["task"],
                                          "turn":turn["id"],"terminal_state":turn["status"]}) is True
        # No release unless independent verifier binds exact canonical request,
        # native task and owned-process quiescence. Unknown remains reserved.
        return self.gate.settle(self.task["id"],{"native_task":turn["task"]},verify)
