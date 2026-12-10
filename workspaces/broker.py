"""A04: bounded, one-shot admission records, not a commissioned dispatcher.

Reuse the existing permission manager's one-shot grant principle in the
Workspaces ledger so revision checks and consumption share one transaction.
The trusted controller supplies verified device enrollment, owner approval
provenance and gateway evidence. No shell, provider or network calls here.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import re
import uuid
import registry
import bindings
import plans

ACTIONS=frozenset({"checkout.inspect","project.test","project.edit","github.commit_push","planner.consult"})
MODELS={"codex":"gpt-6.2-astra","claude":"claude-opus-5-5"}
MAX_TTL=3600

def _time(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value<0:
        raise ValueError("invalid controller clock")
    return value

def _uuid(value):
    return bindings._project(value)

def _hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def arguments_digest(args):
    if not isinstance(args,dict):raise ValueError("expected typed arguments object")
    raw=json.dumps(args,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    if len(raw.encode("utf-8"))>65536:raise ValueError("argument envelope too large")
    return _hash(raw)

@dataclass(frozen=True)
class Scope:
    project_id:str
    plan_digest:str
    task_id:str
    repository_id:str
    branch:str
    device_id:str
    checkout_id:str
    action:str
    args_digest:str
    provider:str=""
    model:str=""
    effort:str=""

    def digest(self):
        _uuid(self.project_id);_uuid(self.device_id)
        plans._digest(self.plan_digest);plans._digest(self.args_digest)
        plans._task_id(self.task_id)
        registry._text(self.repository_id,512);registry._text(self.checkout_id,512)
        # Deliberately conservative branch subset; no main/master or arbitrary refs.
        if (not isinstance(self.branch,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,199}",self.branch)
            or self.branch.lower() in ("main","master","head") or ".." in self.branch
            or self.branch.startswith("refs/") or any(not c or c.startswith(".") or c.endswith((".lock",".")) for c in self.branch.split("/"))):
            raise ValueError("unsupported development branch")
        if self.action not in ACTIONS:raise ValueError("unsupported action")
        if self.action=="planner.consult":
            if self.provider not in MODELS or self.model!=MODELS[self.provider] or self.effort!="high":
                raise ValueError("unsupported planner configuration")
        elif (self.provider,self.model,self.effort)!=("","",""):
            raise ValueError("unexpected planner configuration")
        return _hash(json.dumps(self.__dict__,sort_keys=True,separators=(",",":"),ensure_ascii=False))

def _ready(db):
    registry.configure(db)
    if db.execute("PRAGMA user_version").fetchone()[0]!=registry.SCHEMA_VERSION:
        raise RuntimeError("migrate registry first")

def _target_reason(db,scope):
    if plans._active(db,scope.project_id)!=scope.plan_digest:return "STALE_REVISION"
    doc=plans._read(db,scope.project_id,scope.plan_digest)
    if not any(t["id"]==scope.task_id for t in doc["tasks"]):return "UNKNOWN_TASK"
    for key in (("repository","github.com",scope.repository_id),("checkout",scope.device_id,scope.checkout_id)):
        row=db.execute("SELECT project_id FROM confirmed_bindings WHERE kind=? AND authority=? AND external_id=?",key).fetchone()
        if not row or row[0]!=scope.project_id:return "UNCONFIRMED_TARGET"
    return None

def _event(db,grant,decision,reason,now):
    # Fixed reason codes, never arguments, prompts, credentials or approval text.
    db.execute("INSERT INTO admission_events(grant_id,decision,reason,recorded_at) VALUES (?,?,?,?)",
               (grant,decision,reason,now))

def issue(db,scope,*,owner_approval_ref,now,ttl):
    """Trusted owner-side issuance only; not an MCP tool exposed to a model."""
    digest=scope.digest();_time(now)
    if type(ttl) is not int or not 1<=ttl<=MAX_TTL:raise ValueError("invalid grant ttl")
    approval=_hash(registry._text(owner_approval_ref,512))
    _ready(db)
    with registry.transaction(db):
        if _target_reason(db,scope):raise ValueError("cannot grant an unconfirmed active target")
        grant=str(uuid.uuid4())
        db.execute("INSERT INTO effect_grants VALUES (?,?,?,?,?,?,?,'active')",
                   (grant,scope.project_id,scope.plan_digest,digest,approval,now,now+ttl))
        _event(db,grant,"issue","EXACT_SCOPE_RECORDED",now)
    return grant

def revoke(db,grant,*,now):
    _uuid(grant);_time(now);_ready(db)
    with registry.transaction(db):
        changed=db.execute("UPDATE effect_grants SET state='revoked' WHERE grant_id=? AND state='active'",(grant,)).rowcount==1
        if changed:_event(db,grant,"revoke","OWNER_REVOKED",now)
        return changed

def authorize_once(db,grant,scope,args,*,now,enrolled_devices,gateway_evidence=None,router_select=None):
    """Standalone fixture admission only; production must use atomic scheduler intent."""
    _ready(db)
    with registry.transaction(db):
        return _authorize_in_transaction(db,grant,scope,args,now=now,enrolled_devices=enrolled_devices,
                                         gateway_evidence=gateway_evidence,router_select=router_select)

def _authorize_in_transaction(db,grant,scope,args,*,now,enrolled_devices,gateway_evidence=None,router_select=None):
    """Internal trusted caller: grant and prepared intent commit or roll back together."""
    if not db.in_transaction:raise RuntimeError("scheduler write transaction required")
    _uuid(grant);_time(now)
    try:
        sd=scope.digest()
        arg_match=arguments_digest(args)==scope.args_digest
    except (ValueError,TypeError,OverflowError):
        sd=None;arg_match=False
    reason=None
    if not sd or not arg_match:reason="INVALID_SCOPE_OR_ARGUMENTS"
    else:
        row=db.execute("SELECT project_id,plan_digest,scope_digest,issued,expires,state FROM effect_grants WHERE grant_id=?",(grant,)).fetchone()
        if not row:reason="UNKNOWN_GRANT"
        elif row[5]!="active":reason="GRANT_INACTIVE"
        elif not row[3]<=now<row[4]:reason="GRANT_EXPIRED_OR_NOT_YET_VALID"
        elif row[:3]!=(scope.project_id,scope.plan_digest,sd):reason="SCOPE_MISMATCH"
        elif scope.device_id not in enrolled_devices:reason="DEVICE_NOT_ENROLLED"
        else:reason=_target_reason(db,scope)
    if reason is None and scope.action=="planner.consult":
        # Delegate quota/overage routing to the existing High-only router.
        # No paid fallback, unknown evidence or timeout-based substitution.
        if not callable(router_select) or not isinstance(gateway_evidence,dict):
            reason="GATEWAY_EVIDENCE_UNAVAILABLE"
        else:
            try:
                route=router_select(gateway_evidence.get("quota"),
                      codex_billing=gateway_evidence.get("codex_billing"),
                      claude_billing=gateway_evidence.get("claude_billing"),now=now)
                if (route.get("status")!="selected" or route.get("provider")!=scope.provider
                    or route.get("model")!=scope.model or route.get("effort")!="high"
                    or route.get("admission_required") is not True):
                    reason="GATEWAY_ROUTE_DENIED"
            except Exception:
                reason="GATEWAY_ROUTE_DENIED"
    if reason:
        _event(db,grant,"deny",reason,now)
        return {"authorized":False,"reason":reason,"execution_dispatched":False}
    updated=db.execute("UPDATE effect_grants SET state='consumed' WHERE grant_id=? AND state='active'",(grant,)).rowcount
    if updated!=1:raise RuntimeError("grant transaction invariant")
    _event(db,grant,"allow","EXACT_SCOPE_CONSUMED",now)
    return {"authorized":True,"reason":"EXACT_SCOPE_CONSUMED","execution_dispatched":False}
