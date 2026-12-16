"""C002 trusted composition for A2/A8. No HTTP ingress or paid fallback.
One shared private Router DB; never use a separate DB per agent/run.
"""
import hashlib
import json
import time
import uuid
from pathlib import Path
from dashboard.resource_intelligence import Router, VERSION, alias, fresh, numeric, DISK_RESERVE, HOST_TTL, route, dashboard_view
from gateway.a2_runtime_adapter import RuntimeAdapter, TERMINAL, digest as agent_digest
from workflows.runtime import Dispatcher
from workflows.contract import digest as workflow_digest
from workflows.library import fixture

FIXTURE_DIGEST=workflow_digest(fixture())

def key(prefix,*parts):
    return prefix+":"+hashlib.sha256(json.dumps(parts,separators=(",",":")).encode()).hexdigest()

class AdmissionDenied(PermissionError):
    pass

class ResourceBusy(AdmissionDenied):
    """An otherwise authorized task must remain queued; no new execution."""
    pass

class SharedAdmission:
    """Trusted controller owns evidence, authorization and terminal verification.
    authorize(operation, context) is mandatory; never sourced from job arguments.
    terminal proof callbacks must verify authoritative worker state, identity and
    process termination; a request to cancel is not proof.
    """
    def __init__(self,db_path,registry,usage,authorize):
        self.path=Path(db_path)
        self.registry,self.usage,self.authorize=registry,usage,authorize
    def _check(self,operation,context):
        if self.authorize(operation,context) is not True:
            raise AdmissionDenied("authorization_required")
    def _reserve(self,task,registry,usage,now):
        r=Router(self.path)
        try:
            decision=r.reserve(task,registry,usage,now)
        finally:r.close()
        if decision["status"]!="reserved":
            raise AdmissionDenied(decision.get("reason","admission_denied"))
        return decision
    def native_candidates(self,task,context):
        self._check("agent_dispatch",context)
        if context["provider"]!="codex" or context["scope"] not in ("synthetic","public"):
            raise AdmissionDenied("provider_or_scope_unqualified")
        registry=self.registry()
        usage=self.usage()
        # Capture clock after live provider/worker sampling, not before it.
        now=time.time()
        # No fallback to another provider or worker; source must be current native snapshot.
        if usage.get("auth_mode")!="chatgpt" or usage.get("plan")!="plus":
            raise AdmissionDenied("native_entitlement_unknown")
        credits=usage.get("credit_state") or {}
        if credits.get("hasCredits") is not False or credits.get("unlimited") is not False:
            raise AdmissionDenied("credit_state_unknown_or_present")
        native=[r for r in usage.get("observations",[]) if r.get("provider")=="codex" and r.get("source")=="codex_app_server" and r.get("metric")=="used_percent"]
        if len(native)!=2 or any(not fresh(r.get("observed_at"),now,60) for r in native):
            raise AdmissionDenied("native_quota_stale_or_unknown")
        selected={**registry,"workers":[w for w in registry.get("workers",[]) if w.get("id")==context["worker"]],
                  "providers":[p for p in registry.get("providers",[]) if p.get("id")==context["provider"]]}
        return selected,usage,now
    def reserve_agent(self,task,context):
        selected,usage,now=self.native_candidates(task,context)
        return self._reserve(task,selected,usage,now)
    def reserve_fixture(self,task_id,context):
        # Pure Dagu fixture only: no LLM, network, paid usage, arbitrary command.
        self._check("fixture_dispatch",context)
        if context.get("definition_digest")!=FIXTURE_DIGEST or context.get("project")!="fixture":
            raise AdmissionDenied("fixture_unqualified")
        now=time.time()
        registry=self.registry()
        if registry.get("schema_version")!=VERSION:raise AdmissionDenied("registry_unknown")
        workers=[w for w in registry.get("workers",[]) if w.get("id")==context.get("worker")]
        if len(workers)!=1:raise AdmissionDenied("worker_unknown")
        w=workers[0]
        if (w.get("authorized") is not True or w.get("available") is not True
            or not fresh(w.get("observed_at"),now,HOST_TTL)
            or "fixture" not in w.get("capabilities",[]) or "synthetic" not in w.get("data_classes",[])
            or not numeric(w.get("disk_free_bytes"),DISK_RESERVE)
            or not numeric(w.get("memory_free_percent"),15,100)
            or not numeric(w.get("cpu_busy_percent"),0,95)):
            raise AdmissionDenied("fixture_worker_unavailable")
        # Reuse the same one_active unique index and write transaction as Router.reserve.
        r=Router(self.path)
        try:
            r.db.execute("BEGIN IMMEDIATE")
            if r.db.execute("SELECT 1 FROM leases WHERE task=?",(task_id,)).fetchone():
                raise AdmissionDenied("duplicate_task")
            if r.db.execute("SELECT 1 FROM leases WHERE state='reserved'").fetchone():
                raise AdmissionDenied("concurrency_limit")
            lease=uuid.uuid4().hex
            r.db.execute("INSERT INTO leases VALUES(?,?,?,?,'reserved')",(task_id,lease,w["id"],"fixture"))
            r.db.commit()
            return {"schema_version":VERSION,"status":"reserved","lease":lease,"worker":w["id"],"provider":"fixture"}
        except BaseException:
            r.db.rollback()
            raise
        finally:r.close()
    def active(self,task_id=None):
        r=Router(self.path)
        try:
            q="SELECT task,lease,worker,provider FROM leases WHERE state='reserved'"
            rows=r.db.execute(q+(" AND task=?" if task_id else ""), (task_id,) if task_id else ()).fetchall()
            return [dict(zip(("task","lease","worker","provider"),row)) for row in rows]
        finally:r.close()
    def settle(self,task_id,context,verify):
        # Never infer completion from elapsed time. Trusted verifier checks exact
        # lease, provider/worker, dispatch identity and actual termination.
        rows=self.active(task_id)
        if len(rows)!=1:return False
        row=rows[0]
        if verify({**context,**row}) is not True:return False
        r=Router(self.path)
        try:return r.release(row["lease"],confirmed_terminal=True)
        finally:r.close()
    def view(self):
        # Private projection; do not mount on unauthenticated /api/status.
        v=dashboard_view(self.registry(),self.usage())
        v["reserved_jobs"]=len(self.active())
        return v

class ResourceRuntime(RuntimeAdapter):
    """A2 adapter with mandatory resource admission before native submission."""
    def __init__(self,root,backend,gate,project,worker,verify_terminal):
        super().__init__(root,backend)
        if not alias(project) or not alias(worker):raise ValueError("invalid trusted scope")
        self.gate,self.project,self.worker,self.verify_terminal=gate,project,worker,verify_terminal
    def start_turn(self,sid,prompt,reason,idem,*,resume=False):
        # Same fingerprint and bounds as A2, reject before reserving.
        if not all(isinstance(x,str) and x.strip() for x in (prompt,reason,idem)) or len(prompt)>24000 or len(reason)>1000 or len(idem)>128:
            raise ValueError("bounded prompt, reason and idempotency key required")
        with self.tx() as db:
            s=self.session(db,sid)
            old=db.execute("SELECT * FROM turns WHERE session=? AND idem=?",(sid,idem)).fetchone()
            if old:
                if old["digest"]!=agent_digest(prompt,reason,resume):raise ValueError("idempotency conflict")
                return dict(old)
            prev=self.latest(db,sid)
            if s["closed"] or (prev and (prev["status"]!="completed" or not prev["native_session"])) or bool(prev)!=bool(resume):
                raise AdmissionDenied("session_unqualified")
            if self.backend.model(s["provider"])!=s["model"] or not self.backend.admission(s["provider"]):
                raise AdmissionDenied("native_admission_denied")
        task_id=key("a2",sid,idem)
        context={"session":sid,"request_digest":agent_digest(prompt,reason,resume),"project":self.project,
                 "worker":self.worker,"provider":s["provider"],"scope":s["scope"],"model":s["model"]}
        self.gate.reserve_agent({"id":task_id,"project":self.project,"capability":"coding",
                                 "data_class":s["scope"],"extra_spend_usd":0},context)
        # A failure after reserve is conservative: retain lease until trusted
        # reconciliation. Never retry a potentially launched native turn.
        return super().start_turn(sid,prompt,reason,idem,resume=resume)
    def reconcile(self,sid):
        result=super().reconcile(sid)
        t=result["turn"]
        if t and t["task"] and t["status"] in TERMINAL:
            self.gate.settle(key("a2",sid,t["idem"]),{"session":sid,"native_task":t["task"],
                "turn":t["id"],"terminal_state":t["status"],"project":self.project},self.verify_terminal)
        return result
    status=reconcile
    # Base cancel is request only. No release until reconcile + terminal proof.

class ResourceDispatcher(Dispatcher):
    """A8 pure fixture dispatch under the same one-job lease; no provider calls.
    For future AI nodes use ResourceRuntime, not a nested reservation.
    """
    def __init__(self,ledger,gate,worker,dagu="/opt/homebrew/bin/dagu"):
        super().__init__(ledger,dagu)
        if not alias(worker):raise ValueError("invalid worker")
        self.gate,self.worker=gate,worker
    def run_next(self):
        # Reserve before engine launch; parent Dispatcher keeps its own FIFO lock.
        task_id=key("a8",uuid.uuid4().hex)
        context={"project":"fixture","worker":self.worker,"definition_digest":FIXTURE_DIGEST}
        self.gate.reserve_fixture(task_id,context)
        run=super().run_next()
        # Only normal return and known terminal/paused fixture state are settled.
        # Parent returns None if no launch; exceptions/crashes retain the lease.
        if run is None:
            self.gate.settle(task_id,{"no_dispatch":True},lambda _:True)
        else:
            state=self.ledger.state(run)
            terminal=state["state"] in ("succeeded","failed","canceled","paused")
            events=state["events"]
            # Reconciled ledger alone is not proof old engine terminated.
            # Require this dispatch's final event and an observed engine exit.
            last=events[-1] if events else {}
            verified=terminal and last.get("kind")==state["state"] and (
                type(last.get("payload",{}).get("engine_exit")) is int or
                state["reason"]=="definition not qualified")
            if verified:self.gate.settle(task_id,{"run":run,"terminal_state":state["state"]},lambda _:True)
        return run
