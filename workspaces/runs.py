"""A06: persistent one-shot Git push boundary and read-only reconciliation.

Trusted local adapters must supply authenticated target observations and
verified acceptance evidence. This module never invokes Git or a provider.
No automatic retry, lease takeover, force push, or unattended dispatch.
"""
from dataclasses import dataclass
import re
import hmac
import registry
import bindings
import plans
import broker
import scheduler

HEARTBEAT_MAX_AGE=30
OBSERVATION_MAX_AGE=15

@dataclass(frozen=True)
class Observation:
    repository_id:str
    branch:str
    sha:str
    observed_at:float

def _sha(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}",value):
        raise ValueError("invalid git object identity")
    return value

def _worker(token):
    return broker._hash(bindings._project(token))

def _fence(generation):
    if type(generation) is not int or generation<1:raise ValueError("invalid generation")

def _run(db,run_id,generation):
    bindings._project(run_id);_fence(generation)
    row=db.execute("""SELECT r.project_id,r.plan_digest,r.task_id,r.device_id,r.checkout_id,r.repository_id,
                       r.branch,r.generation,r.lease_until,r.state,i.scope_digest,i.grant_id,i.action
                       FROM scheduler_runs r JOIN scheduler_intents i USING(run_id)
                       WHERE r.run_id=?""",(run_id,)).fetchone()
    if not row or row[7]!=generation:raise ValueError("unknown or stale run")
    if row[12]!="github.commit_push":raise ValueError("not a push intent")
    return row

def _effect(db,run_id):
    row=db.execute("""SELECT expected_base,desired_sha,worker_digest,heartbeat_at,state,
                      started_at,observed_sha,receipt_digest FROM push_effects WHERE run_id=?""",(run_id,)).fetchone()
    if not row:raise ValueError("missing durable push expectation")
    return row

def _fresh(observation,row,now):
    if not isinstance(observation,Observation):return False
    try:
        _sha(observation.sha);broker._time(observation.observed_at)
    except ValueError:return False
    return (observation.repository_id==row[5] and observation.branch==row[6]
            and 0<=now-observation.observed_at<=OBSERVATION_MAX_AGE)

def _worker_live(row,effect,token,now):
    return (row[9]=="claimed" and now<row[8]
            and 0<=now-effect[3]<=HEARTBEAT_MAX_AGE
            and hmac.compare_digest(effect[2],_worker(token)))

def prepare_push(db,run_id,generation,scope,args,*,worker_token,now):
    """Persist exact approved base and desired SHA, not arbitrary command arguments."""
    broker._time(now);worker=_worker(worker_token)
    if not isinstance(args,dict) or set(args)!={"expected_base","desired_sha"}:
        raise ValueError("push arguments must contain only exact object IDs")
    base,desired=_sha(args["expected_base"]),_sha(args["desired_sha"])
    if base==desired or len(base)!=len(desired):raise ValueError("invalid push transition")
    if scope.action!="github.commit_push" or broker.arguments_digest(args)!=scope.args_digest:
        raise ValueError("argument or action mismatch")
    broker._ready(db)
    with registry.transaction(db):
        row=_run(db,run_id,generation)
        if row[10]!=scope.digest() or row[9]!="claimed" or now>=row[8]:
            raise ValueError("stale or mismatched claim")
        existing=db.execute("SELECT expected_base,desired_sha,worker_digest FROM push_effects WHERE run_id=?",(run_id,)).fetchone()
        if existing:
            if existing!=(base,desired,worker):raise ValueError("conflicting push expectation")
            return False
        if db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?",(row[0],)).fetchone():
            raise ValueError("paused project")
        db.execute("""INSERT INTO push_effects(run_id,expected_base,desired_sha,worker_digest,heartbeat_at,state)
                      VALUES (?,?,?,?,?,'prepared')""",(run_id,base,desired,worker,now))
        return True

def renew(db,run_id,generation,*,worker_token,now,lease_seconds):
    """Only the still-live original worker can renew. Never resurrect an expired lease."""
    broker._time(now)
    if type(lease_seconds) is not int or not 1<=lease_seconds<=600:raise ValueError("invalid lease")
    broker._ready(db)
    with registry.transaction(db):
        row=_run(db,run_id,generation);effect=_effect(db,run_id)
        if not _worker_live(row,effect,worker_token,now) or effect[4]=="reconciled":
            raise ValueError("stale worker requires reconciliation")
        if db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?",(row[0],)).fetchone():
            raise ValueError("paused project")
        db.execute("UPDATE scheduler_runs SET lease_until=? WHERE run_id=?",(max(row[8],now+lease_seconds),run_id))
        db.execute("UPDATE push_effects SET heartbeat_at=? WHERE run_id=?",(now,run_id))
        return True

def begin_push(db,run_id,generation,*,worker_token,now,observation,enrolled_devices):
    """Commit a single start marker before any external effect.

    A real adapter must additionally enforce the exact non-force destination
    transition, verify repository/checkout/branch and worker liveness at the
    execution boundary. The returned permit is not a Git invocation.
    """
    broker._time(now);broker._ready(db)
    with registry.transaction(db):
        row=_run(db,run_id,generation);effect=_effect(db,run_id)
        def blocked(reason):return {"status":reason,"permit":False,"execution_dispatched":False}
        if effect[4]!="prepared":return blocked("RECONCILIATION_REQUIRED")
        if not _worker_live(row,effect,worker_token,now):return blocked("STALE_WORKER")
        if row[3] not in enrolled_devices:return blocked("DEVICE_NOT_ENROLLED")
        if plans._active(db,row[0])!=row[1]:return blocked("STALE_REVISION")
        if db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?",(row[0],)).fetchone():return blocked("PROJECT_PAUSED")
        grant=db.execute("SELECT issued,expires,state FROM effect_grants WHERE grant_id=?",(row[11],)).fetchone()
        if not grant or grant[2]!="consumed" or not grant[0]<=now<grant[1]:return blocked("GRANT_NOT_CURRENT")
        if not _fresh(observation,row,now) or observation.sha!=effect[0]:return blocked("TARGET_UNVERIFIED")
        db.execute("UPDATE push_effects SET state='started',started_at=? WHERE run_id=?",(now,run_id))
        return {"status":"START_RECORDED","permit":True,"execution_dispatched":False}

def reconcile_push(db,run_id,generation,*,now,observation,worker_quiescent,acceptance_digest,accepted_sha):
    """Read-only destination verification, even after lease expiry.

    Requires trusted observation and independently verified acceptance for
    exact desired SHA. A missing, old or different SHA is never permission
    to retry. Quiescence must come from a trusted adapter, not model input.
    """
    broker._time(now);broker._ready(db)
    with registry.transaction(db):
        row=_run(db,run_id,generation);effect=_effect(db,run_id)
        def result(status):return {"status":status,"retry_permitted":False,"execution_dispatched":False}
        if effect[4]=="reconciled":return result("ALREADY_RECONCILED")
        if effect[4]!="started":return result("NOT_STARTED")
        if worker_quiescent is not True:return result("WORKER_NOT_QUIESCENT")
        if not _fresh(observation,row,now) or observation.observed_at<effect[5]:return result("TARGET_UNVERIFIED")
        if observation.sha==effect[0]:return result("BASE_STILL_PRESENT")
        if observation.sha!=effect[1]:return result("TARGET_AMBIGUOUS")
        try:plans._digest(acceptance_digest)
        except ValueError:return result("ACCEPTANCE_MISSING")
        if accepted_sha!=effect[1]:return result("ACCEPTANCE_SHA_MISMATCH")
        receipt=scheduler._hash([run_id,generation,row[5],row[6],effect[0],effect[1],acceptance_digest])
        if db.execute("UPDATE scheduler_intents SET state='reconciled' WHERE run_id=? AND state='prepared'",(run_id,)).rowcount!=1:
            raise RuntimeError("intent state mismatch")
        db.execute("UPDATE push_effects SET state='reconciled',observed_sha=?,receipt_digest=? WHERE run_id=?",(observation.sha,receipt,run_id))
        db.execute("UPDATE scheduler_runs SET state='completed',evidence_digest=? WHERE run_id=? AND state='claimed'",(receipt,run_id))
        return result("RECONCILED")
