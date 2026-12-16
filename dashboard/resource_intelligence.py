"""Resource Intelligence v1: private registry, policy admission and one-job lease.
No network, agent launch, payment, or process cancellation. Integrators must
enforce a denied decision at dispatch and recheck revocation before execution.
"""
import json
import math
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

VERSION="resource-intelligence.v1"
ALIAS=re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")
NATIVE={"codex":"codex_app_server","claude":"claude_statusline"}
WINDOWS={300,10080}
TTL=300
HOST_TTL=120
DISK_RESERVE=20*1024**3

def alias(x):
    return isinstance(x,str) and ALIAS.fullmatch(x) is not None

def numeric(x,lo=0,hi=float("inf")):
    return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi

def fresh(stamp,now,ttl):
    return numeric(stamp) and 0<=now-stamp<=ttl

def valid_approval(approval,task,worker,provider,now):
    return (isinstance(approval,dict) and approval.get("approved") is True
            and approval.get("project")==task.get("project")
            and approval.get("worker")==worker.get("id")
            and approval.get("provider")==provider.get("id")
            and approval.get("capability")==task.get("capability")
            and approval.get("data_class")==task.get("data_class")
            and numeric(approval.get("expires_at"),now+0.001)
            and approval.get("extra_spend_usd")==0
            and type(approval.get("extra_spend_usd")) in (int,float))

def quota_status(provider,observations,now):
    source=NATIVE.get(provider.get("id"))
    if not source:return "unsupported_provider"
    # Both verified windows must be present; no inferred reset from elapsed time.
    for minutes in sorted(WINDOWS):
        rows=[r for r in observations if r.get("provider")==provider["id"]
              and r.get("source")==source and r.get("quota_pool_id")==provider.get("quota_pool_id")
              and r.get("window_minutes")==minutes and r.get("metric")=="used_percent"
              and r.get("scope")=="account"]
        if len(rows)!=1:return "quota_unknown"
        r=rows[0]
        if (r.get("evidence")!="quota" or r.get("unit")!="percent"
            or not fresh(r.get("observed_at"),now,TTL)
            or not numeric(r.get("value"),0,100)
            or not numeric(r.get("window_end"),now+0.001)):
            return "quota_unknown"
        if r["value"]>=100:return "quota_exhausted"
    return None

def admission(task,worker,provider,observations,approvals,now):
    if not all(alias(task.get(k)) for k in ("id","project","capability","data_class")):
        return "invalid_task"
    if not alias(worker.get("id")) or not alias(provider.get("id")):
        return "invalid_resource"
    if (type(task.get("extra_spend_usd")) not in (int,float)
        or task["extra_spend_usd"]!=0):return "budget_denied"
    if not any(valid_approval(a,task,worker,provider,now) for a in approvals):
        return "approval_required"
    if worker.get("authorized") is not True or provider.get("authorized") is not True:
        return "authorization_required"
    if worker.get("available") is not True or not fresh(worker.get("observed_at"),now,HOST_TTL):
        return "worker_unavailable"
    if task["capability"] not in worker.get("capabilities",[]) or task["capability"] not in provider.get("capabilities",[]):
        return "capability_missing"
    if task["data_class"] not in worker.get("data_classes",[]) or task["data_class"] not in provider.get("data_classes",[]):
        return "privacy_denied"
    if not numeric(worker.get("disk_free_bytes"),DISK_RESERVE):return "disk_reserve"
    if not numeric(worker.get("memory_free_percent"),15,100):return "memory_pressure_or_unknown"
    if not numeric(worker.get("cpu_busy_percent"),0,95):return "cpu_pressure_or_unknown"
    if provider.get("auth_mode")!="subscription" or not fresh(provider.get("observed_at"),now,TTL):
        return "entitlement_unknown"
    if provider.get("extra_billing_disabled") is not True or not fresh(provider.get("billing_observed_at"),now,TTL):
        return "billing_unknown_or_enabled"
    return quota_status(provider,observations,now)

def route(task,registry,usage,now=None):
    now=time.time() if now is None else now
    if registry.get("schema_version")!=VERSION or usage.get("schema_version")!="usage.v1":
        return {"schema_version":VERSION,"status":"blocked","reason":"unsupported_schema"}
    # Caller is the authenticated Core policy service, not an untrusted job client.
    rejected=[]
    eligible=[]
    for worker in registry.get("workers",[]):
        for provider in registry.get("providers",[]):
            reason=admission(task,worker,provider,usage.get("observations",[]),registry.get("approvals",[]),now)
            if reason:rejected.append({"worker":worker.get("id"),"provider":provider.get("id"),"reason":reason})
            else:eligible.append((worker["cpu_busy_percent"],worker["id"],provider["id"]))
    if not eligible:return {"schema_version":VERSION,"status":"blocked","reason":"no_eligible_resource","rejections":rejected}
    _,worker,provider=min(eligible)
    return {"schema_version":VERSION,"status":"eligible","worker":worker,"provider":provider}

class Router:
    """One global durable lease. Expiration never silently permits duplicate work."""
    def __init__(self,path):
        path=Path(path).expanduser()
        if path.is_symlink():raise ValueError("symlink rejected")
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(str(path),os.O_CREAT|os.O_RDWR|getattr(os,"O_NOFOLLOW",0),0o600)
        try:os.fchmod(fd,0o600)
        finally:os.close(fd)
        self.db=sqlite3.connect(str(path),timeout=10,isolation_level=None)
        self.db.execute("CREATE TABLE IF NOT EXISTS leases (task TEXT PRIMARY KEY, lease TEXT UNIQUE, worker TEXT, provider TEXT, state TEXT)")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_active ON leases(state) WHERE state='reserved'")
    def close(self):self.db.close()
    def reserve(self,task,registry,usage,now=None):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            decision=route(task,registry,usage,now)
            if decision["status"]!="eligible":
                self.db.commit();return decision
            if self.db.execute("SELECT 1 FROM leases WHERE task=?",(task["id"],)).fetchone():
                self.db.commit();return {"schema_version":VERSION,"status":"blocked","reason":"duplicate_task"}
            if self.db.execute("SELECT 1 FROM leases WHERE state='reserved'").fetchone():
                self.db.commit();return {"schema_version":VERSION,"status":"blocked","reason":"concurrency_limit"}
            lease=uuid.uuid4().hex
            self.db.execute("INSERT INTO leases VALUES(?,?,?,?,'reserved')",(task["id"],lease,decision["worker"],decision["provider"]))
            self.db.commit()
            return {**decision,"status":"reserved","lease":lease}
        except BaseException:
            self.db.rollback();raise
    def release(self,lease,confirmed_terminal=False):
        # Unknown effects stay reserved until the authoritative worker reconciles.
        if confirmed_terminal is not True:return False
        self.db.execute("BEGIN IMMEDIATE")
        try:
            # Native receipts have a dedicated independently verified settlement
            # path. A legacy boolean or SharedAdmission callback cannot release.
            for table in ("resource_native_receipts","resource_run_bindings"):
                has=self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
                if has and self.db.execute("SELECT 1 FROM "+table+" WHERE lease=?",(lease,)).fetchone():
                    self.db.rollback();return False
            changed=self.db.execute("UPDATE leases SET state='released' WHERE lease=? AND state='reserved'",(lease,)).rowcount==1
            self.db.commit();return changed
        except BaseException:
            self.db.rollback();raise

def dashboard_view(registry,usage,now=None):
    now=time.time() if now is None else now
    # Private authenticated caller only. Whitelisted aliases/fields; no raw payload.
    workers=[]
    for w in registry.get("workers",[]):
        if not alias(w.get("id")):continue
        workers.append({k:w.get(k) for k in ("id","available","observed_at","cpu_busy_percent","memory_free_percent","ram_total_bytes","swap_used_bytes","gpu_busy_percent","gpu_cores","disk_free_bytes","disk_total_bytes")})
        workers[-1]["fresh"]=fresh(w.get("observed_at"),now,HOST_TTL)
    providers=[]
    for p in registry.get("providers",[]):
        if not alias(p.get("id")):continue
        windows=[]
        for r in usage.get("observations",[]):
            if (r.get("provider")==p["id"] and r.get("source")==NATIVE.get(p["id"])
                and r.get("metric")=="used_percent" and r.get("quota_pool_id")==p.get("quota_pool_id")
                and r.get("scope")=="account" and r.get("window_minutes") in WINDOWS):
                windows.append({k:r.get(k) for k in ("source","evidence","value","unit","observed_at","window_minutes","window_end")})
        providers.append({"id":p["id"],"authorized":p.get("authorized") is True,
                          "quota_windows":windows,
                          "billing_verified_disabled":p.get("extra_billing_disabled") is True and fresh(p.get("billing_observed_at"),now,TTL),
                          "quota_status":quota_status(p,usage.get("observations",[]),now) or "available"})
    return {"schema_version":VERSION,"workers":workers,"providers":providers,"incremental_spend_ceiling_usd":0,"concurrency_limit":1}
