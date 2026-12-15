"""A9 qualification boundary over the existing Workspaces broker.

Controller-owned inputs only: never expose these dataclasses or grant issuance
as MCP arguments. This is a fixture admission boundary, not a commissioned
dispatcher, authentication service, OS sandbox, or replacement scheduler.
"""
from dataclasses import dataclass
import math
import re
import registry
import broker

ROLE_ACTIONS = {
    ("developer", 2): frozenset({"checkout.inspect", "project.test", "project.edit", "github.commit_push"}),
    ("operator", 3): frozenset({"checkout.inspect", "project.test"}),
}
SHA = re.compile(r"[a-f0-9]{64}")
GIT_SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
CODE_SHA = re.compile(r"[a-f0-9]{40}")
PROFILES = frozenset({"unit", "contract", "regression"})

@dataclass(frozen=True)
class Principal:
    agent_id: str
    worker_id: str
    device_id: str
    role: str
    authenticated: bool

@dataclass(frozen=True)
class Envelope:
    # Loaded from the trusted owner policy store, not from the request.
    project_id: str
    repository_id: str
    checkout_id: str
    branch: str
    plan_digest: str
    agent_id: str
    worker_id: str
    device_id: str
    role: str
    level: int
    task_ids: tuple
    tools: tuple  # (action, immutable tool/schema digest) pairs
    approval_digest: str
    issued_at: float
    expires_at: float
    max_seconds: int
    max_parallel: int
    data_class: str
    active: bool = True
    allowed_external_actions: tuple = ()

@dataclass(frozen=True)
class Observation:
    # Produced by the trusted controller, not by a model.
    checked_at: float
    elapsed_seconds: float
    requested_seconds: int
    active_jobs: int
    paid_cost_minor: int
    quota_state: str
    tool_digest: str
    data_class: str
    global_stop: bool
    qualified_operation: bool = False
    external_transfer: bool = False

def _digest(value, pattern=SHA):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0

def _path(value):
    # Lexical validation only. A real adapter must enforce no-follow access
    # at execution time and restrict the process filesystem independently.
    if not isinstance(value, str) or not 0 < len(value) <= 300:
        return False
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", value):
        return False
    parts = value.split("/")
    return all(p and not p.startswith(".") and
               not re.search(r"(credential|secret|password|token|private[-_]?key|auth\.json)", p, re.I)
               and not p.lower().endswith((".pem", ".key", ".p12", ".pfx"))
               for p in parts)

def _arguments(action, args):
    if not isinstance(args, dict):
        return False
    if action == "checkout.inspect":
        return args == {}
    if action == "project.test":
        return set(args) == {"profile"} and isinstance(args["profile"], str) and args["profile"] in PROFILES
    if action == "project.edit":
        return set(args) == {"path", "content_sha256"} and _path(args["path"]) and _digest(args["content_sha256"])
    if action == "github.commit_push":
        return (set(args) == {"expected_base", "desired_sha"} and
                _digest(args["expected_base"], GIT_SHA) and _digest(args["desired_sha"], GIT_SHA) and
                len(args["expected_base"]) == len(args["desired_sha"]) and
                args["expected_base"] != args["desired_sha"])
    return False

def decision(envelope, principal, scope, args, obs, *, now, protected_branches):
    """Pure default-deny RBAC/ABAC/capability intersection; fixed reasons."""
    if not isinstance(envelope, Envelope) or not isinstance(principal, Principal) or not isinstance(obs, Observation) or not isinstance(scope, broker.Scope):
        return "INVALID_CONTEXT"
    if obs.global_stop is not False or envelope.active is not True:
        return "STOPPED_OR_REVOKED"
    if principal.authenticated is not True:
        return "IDENTITY_UNVERIFIED"
    if (principal.agent_id, principal.worker_id, principal.device_id, principal.role) != (
        envelope.agent_id, envelope.worker_id, envelope.device_id, envelope.role):
        return "PRINCIPAL_MISMATCH"
    if type(envelope.level) is not int or not isinstance(envelope.role, str):
        return "ROLE_DENIED"
    if scope.action not in ROLE_ACTIONS.get((envelope.role, envelope.level), ()):
        return "ROLE_DENIED"
    if envelope.level == 3 and obs.qualified_operation is not True:
        return "OPERATION_UNQUALIFIED"
    if (scope.project_id, scope.repository_id, scope.checkout_id, scope.branch, scope.plan_digest, scope.device_id) != (
        envelope.project_id, envelope.repository_id, envelope.checkout_id, envelope.branch, envelope.plan_digest, envelope.device_id):
        return "TARGET_MISMATCH"
    if not isinstance(envelope.task_ids, tuple) or scope.task_id not in envelope.task_ids:
        return "TASK_DENIED"
    if (not isinstance(protected_branches, frozenset) or
        scope.branch in protected_branches or
        not scope.branch.startswith(("agents/" + envelope.agent_id + "/", "workstream/"))):
        return "BRANCH_DENIED"
    if not _digest(envelope.approval_digest):
        return "APPROVAL_UNVERIFIED"
    if not all(_number(v) for v in (now, envelope.issued_at, envelope.expires_at, obs.checked_at, obs.elapsed_seconds)):
        return "INVALID_CLOCK"
    if not envelope.issued_at <= now < envelope.expires_at or envelope.expires_at - envelope.issued_at > 3600:
        return "ENVELOPE_EXPIRED"
    if not 0 <= now - obs.checked_at <= 15:
        return "OBSERVATION_STALE"
    if (type(envelope.max_seconds) is not int or not 1 <= envelope.max_seconds <= 3600 or
        type(obs.requested_seconds) is not int or not 1 <= obs.requested_seconds <= envelope.max_seconds or
        obs.elapsed_seconds + obs.requested_seconds > envelope.max_seconds or
        now + obs.requested_seconds > envelope.expires_at):
        return "TIME_LIMIT"
    if (type(envelope.max_parallel) is not int or envelope.max_parallel != 1 or
        type(obs.active_jobs) is not int or obs.active_jobs != 0):
        return "CONCURRENCY_LIMIT"
    if type(obs.paid_cost_minor) is not int or obs.paid_cost_minor != 0:
        return "PAID_COST_DENIED"
    # Only local, non-provider typed operations are admitted in this slice.
    if obs.quota_state != "not_required":
        return "QUOTA_OR_PROVIDER_UNQUALIFIED"
    if (envelope.data_class not in ("public", "synthetic", "internal") or
        obs.data_class != envelope.data_class):
        return "DATA_TRANSFER_DENIED"
    # A Git push is necessarily an external effect. This slice qualifies
    # only public-source pushes with an explicit owner envelope allowance;
    # private-target egress requires a commissioned destination adapter.
    if scope.action == "github.commit_push":
        if (obs.external_transfer is not True or envelope.data_class != "public" or
            not isinstance(envelope.allowed_external_actions, tuple) or
            scope.action not in envelope.allowed_external_actions):
            return "DATA_TRANSFER_DENIED"
    elif obs.external_transfer is not False:
        return "DATA_TRANSFER_DENIED"
    try:
        pins = dict(envelope.tools)
        if len(pins) != len(envelope.tools) or not _digest(obs.tool_digest) or pins.get(scope.action) != obs.tool_digest:
            return "TOOL_UNPINNED"
        if not _arguments(scope.action, args) or broker.arguments_digest(args) != scope.args_digest:
            return "ARGUMENTS_DENIED"
        scope.digest()
    except (ValueError, TypeError, AttributeError, OverflowError):
        return "INVALID_SCOPE"
    return "ELIGIBLE"

def install_fixture_audit(db):
    """Explicit isolated migration for review; never auto-migrate live state."""
    broker._ready(db)
    with registry.transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS a9_qualification_events (
          event_id INTEGER PRIMARY KEY, observed_at REAL NOT NULL,
          code_sha TEXT NOT NULL, scope_digest TEXT, decision TEXT NOT NULL,
          reason TEXT NOT NULL, execution_dispatched INTEGER NOT NULL CHECK(execution_dispatched=0))""")
        for verb in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS a9_no_{verb.lower()}
               BEFORE {verb} ON a9_qualification_events BEGIN
               SELECT RAISE(ABORT, 'append only'); END""")

def authorize_fixture(db, grant, envelope, principal, scope, args, obs, *,
                      now, protected_branches, enrolled_devices, code_sha):
    """Reuse broker grant consumption and log atomically; no dispatch permit.

    Production integration must use the scheduler transaction, authenticated
    context, durable resource reservations, local policy and adapter fencing.
    """
    if not _number(now) or not _digest(code_sha, CODE_SHA):
        raise ValueError("invalid trusted evidence identity")
    broker._ready(db)
    with registry.transaction(db):
        try:
            reason = decision(envelope, principal, scope, args, obs, now=now,
                              protected_branches=protected_branches)
        except (ValueError, TypeError, AttributeError, OverflowError):
            reason = "INVALID_CONTEXT"
        try:
            sd = scope.digest()
        except (ValueError, TypeError, AttributeError, OverflowError):
            sd = None
        if reason == "ELIGIBLE":
            row = db.execute("SELECT approval_digest FROM effect_grants WHERE grant_id=?", (grant,)).fetchone()
            if not row or row[0] != envelope.approval_digest:
                reason = "GRANT_APPROVAL_MISMATCH"
            elif db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?", (scope.project_id,)).fetchone():
                reason = "PROJECT_PAUSED"
            else:
                result = broker._authorize_in_transaction(db, grant, scope, args, now=now,
                    enrolled_devices=enrolled_devices)
                reason = result["reason"]
        allowed = reason == "EXACT_SCOPE_CONSUMED"
        db.execute("""INSERT INTO a9_qualification_events
            (observed_at,code_sha,scope_digest,decision,reason,execution_dispatched)
            VALUES (?,?,?,?,?,0)""", (now,code_sha,sd,"allow" if allowed else "deny",reason))
        return {"authorized": allowed, "reason": reason, "execution_dispatched": False}
