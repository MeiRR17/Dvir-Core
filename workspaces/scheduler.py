"""A05: transactionally select one eligible task and prepare one effect.

No external dispatcher. Trusted controller must authenticate conversation,
device observations, owner grants and gateway evidence. A06 commissions
receipt reconciliation, lease renewal, fencing at dispatch and recovery.
An expired lease never permits automatic takeover.
"""
import hashlib
import json
import uuid
import registry
import plans
import bindings
import broker

def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def _ready(db):
    broker._ready(db)

def _response(db,row,replay):
    disposition,run=row
    out={"status":disposition,"run_id":run,"replay":replay,"execution_dispatched":False}
    if run:
        r=db.execute("SELECT task_id,generation,state,lease_until FROM scheduler_runs WHERE run_id=?",(run,)).fetchone()
        out.update(task_id=r[0],generation=r[1],run_state=r[2],lease_until=r[3])
    return out

def _bound(db,account,conversation,project):
    row=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind='chat_conversation' AND authority=? AND external_id=?",(account,conversation)).fetchone()
    return bool(row and row[0]==project)

def set_paused(db,project_id,paused):
    """Trusted owner intent; not an authenticated transport."""
    bindings._project(project_id)
    if type(paused) is not bool:raise ValueError("invalid pause")
    _ready(db)
    with registry.transaction(db):
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone():
            raise ValueError("unknown project")
        if paused:db.execute("INSERT OR IGNORE INTO scheduler_pauses VALUES (?)",(project_id,))
        else:db.execute("DELETE FROM scheduler_pauses WHERE project_id=?",(project_id,))

def claim(db,request_id,account,conversation,scope,grant,args,*,now,lease_seconds,enrolled_devices,gateway_evidence=None,router_select=None):
    """Prepare one exact effect for next task; return a durable receipt.

    Scope/grant are already issued by trusted controller for proposed next
    task; eligibility is recomputed under the same write transaction. A
    blocked or busy request remains a receipt; a fresh owner request is
    required to try again. Replays cannot advance a second task.
    """
    bindings._project(request_id)
    registry._text(account,200);registry._text(conversation,512)
    broker._time(now)
    if type(lease_seconds) is not int or not 1<=lease_seconds<=600:raise ValueError("invalid lease")
    sd=scope.digest()
    broker._uuid(grant)
    fingerprint=_hash([account,conversation,sd,grant,broker.arguments_digest(args)])
    _ready(db)
    with registry.transaction(db):
        if not _bound(db,account,conversation,scope.project_id):
            return {"status":"UNBOUND_CONVERSATION","run_id":None,"replay":False,"execution_dispatched":False}
        previous=db.execute("SELECT binding_digest,disposition,run_id FROM scheduler_requests WHERE request_id=?",(request_id,)).fetchone()
        if previous:
            if previous[0]!=fingerprint:
                return {"status":"REQUEST_ID_CONFLICT","run_id":None,"replay":False,"execution_dispatched":False}
            return _response(db,previous[1:],True)
        def record(disposition,run=None):
            db.execute("INSERT INTO scheduler_requests VALUES (?,?,?,?,?,?)",
                       (request_id,fingerprint,scope.project_id,run,disposition,now))
            return _response(db,(disposition,run),False)
        if plans._active(db,scope.project_id)!=scope.plan_digest:return record("STALE_REVISION")
        if db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?",(scope.project_id,)).fetchone():
            return record("PROJECT_PAUSED")
        busy=db.execute("SELECT run_id,lease_until FROM scheduler_runs WHERE project_id=? AND state='claimed'",(scope.project_id,)).fetchone()
        if busy:return record("RECONCILIATION_REQUIRED" if busy[1]<=now else "PROJECT_BUSY",busy[0])
        if db.execute("""SELECT 1 FROM scheduler_runs WHERE state='claimed'
                      AND ((device_id=? AND checkout_id=?) OR (repository_id=? AND branch=?))""",
                      (scope.device_id,scope.checkout_id,scope.repository_id,scope.branch)).fetchone():
            return record("TARGET_BUSY")
        doc=plans._read(db,scope.project_id,scope.plan_digest)
        completed={r[0] for r in db.execute("SELECT task_id FROM scheduler_runs WHERE project_id=? AND plan_digest=? AND state='completed'",(scope.project_id,scope.plan_digest))}
        next_task=next((t for t in doc["tasks"] if t["id"] not in completed and set(t["depends_on"])<=completed),None)
        if next_task is None:return record("PLAN_COMPLETE" if len(completed)==len(doc["tasks"]) else "DEPENDENCIES_BLOCKED")
        if next_task["id"]!=scope.task_id:return record("NEXT_TASK_MISMATCH")
        decision=broker._authorize_in_transaction(db,grant,scope,args,now=now,enrolled_devices=enrolled_devices,
                                                   gateway_evidence=gateway_evidence,router_select=router_select)
        if not decision["authorized"]:return record(decision["reason"])
        run=str(uuid.uuid4())
        generation=db.execute("SELECT COALESCE(MAX(generation),0)+1 FROM scheduler_runs WHERE project_id=?",(scope.project_id,)).fetchone()[0]
        db.execute("""INSERT INTO scheduler_runs(run_id,project_id,plan_digest,task_id,device_id,checkout_id,repository_id,branch,generation,lease_until,state)
                      VALUES (?,?,?,?,?,?,?,?,?,?,'claimed')""",
                   (run,scope.project_id,scope.plan_digest,scope.task_id,scope.device_id,scope.checkout_id,scope.repository_id,scope.branch,generation,now+lease_seconds))
        operation=_hash([scope.project_id,scope.plan_digest,scope.task_id,sd])
        db.execute("INSERT INTO scheduler_intents(run_id,grant_id,scope_digest,operation_key,state,action) VALUES (?,?,?,?,'prepared',?)",(run,grant,sd,operation,scope.action))
        return record("CLAIMED",run)

def record_verified_completion(db,run_id,generation,*,evidence_digest,now):
    """Trusted receipt adapter boundary, not independent evidence validation.

    A05 fixtures only. No remote effect proof or automatic completion is
    implemented here. A06 must validate actual destination receipts.
    """
    bindings._project(run_id);plans._digest(evidence_digest);broker._time(now)
    if type(generation) is not int or generation<1:raise ValueError("invalid generation")
    _ready(db)
    with registry.transaction(db):
        row=db.execute("SELECT generation,state,lease_until,evidence_digest FROM scheduler_runs WHERE run_id=?",(run_id,)).fetchone()
        if not row or row[0]!=generation:raise ValueError("unknown or stale run")
        intent=db.execute("SELECT action FROM scheduler_intents WHERE run_id=?",(run_id,)).fetchone()
        if not intent or intent[0]!="project.test":raise ValueError("requires action-specific reconciliation")
        if row[1]=="completed":
            if row[3]!=evidence_digest:raise ValueError("conflicting completion receipt")
            return False
        if row[2]<=now:raise ValueError("expired claim requires reconciliation")
        if db.execute("UPDATE scheduler_intents SET state='reconciled' WHERE run_id=? AND state='prepared'",(run_id,)).rowcount!=1:
            raise RuntimeError("missing prepared intent")
        db.execute("UPDATE scheduler_runs SET state='completed',evidence_digest=? WHERE run_id=?",(evidence_digest,run_id))
        return True
