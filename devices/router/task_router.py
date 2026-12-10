"""Pure fleet routing policy. Does not connect, grant permissions or run tasks.

Snapshots must come from the controller's authenticated device observations,
not from planner output. Revalidate target and authorization before execution.
"""
from dataclasses import dataclass
from math import isfinite
import uuid

ROLE_ORDER = {
    "development": ("mobility", "home-server", "windows-worker"),
    "model-inference": ("home-server", "windows-worker"),
    "backup": ("storage", "disaster-recovery", "home-server"),
    "diagnostics": ("mobility", "home-server", "windows-worker", "disaster-recovery", "storage"),
}
MAX_AGE_SECONDS = 60


@dataclass(frozen=True)
class Snapshot:
    node_id: str
    role: str
    observed_at: float
    connected: bool
    verified: bool
    capabilities: frozenset
    projects: frozenset
    permitted_operations: frozenset
    busy: bool = False


@dataclass(frozen=True)
class Request:
    operation: str
    project: str
    required_capabilities: frozenset
    target_id: str = None


def canonical_id(value):
    if not isinstance(value, str):
        raise ValueError("invalid node identity")
    return str(uuid.UUID(value))


def valid_name(value):
    return (isinstance(value, str) and 0 < len(value) <= 120
            and value.strip() == value and value not in (".", "..")
            and not any(c in value for c in ("/", "\\", ":", "\x00")))


def valid_time(value):
    return type(value) in (float, int) and isfinite(value)


def valid_names(values):
    return isinstance(values, frozenset) and all(valid_name(x) for x in values)


def route(request, snapshots, *, now):
    """Return a deterministic recommendation or explicit block; never dispatch."""
    if not isinstance(request, Request) or request.operation not in ROLE_ORDER:
        raise ValueError("unknown operation")
    if not valid_name(request.project) or not valid_names(request.required_capabilities):
        raise ValueError("invalid request scope")
    if not valid_time(now):
        raise ValueError("invalid controller time")
    wanted = canonical_id(request.target_id) if request.target_id is not None else None
    rows = list(snapshots)
    if any(not isinstance(s, Snapshot) for s in rows):
        raise ValueError("invalid device observation")
    ids = [canonical_id(s.node_id) for s in rows]
    if len(set(ids)) != len(ids):
        return {"status": "blocked", "reason": "duplicate_device_identity", "target_id": None}
    if wanted is not None and wanted not in ids:
        return {"status": "blocked", "reason": "explicit_target_unknown", "target_id": None}
    roles = ROLE_ORDER[request.operation]
    candidates = []
    excluded = {}
    for s, node in zip(rows, ids):
        if wanted is not None and node != wanted:
            continue
        reasons = []
        if s.connected is not True or s.verified is not True:
            reasons.append("connection_unverified")
        if not valid_time(s.observed_at) or not 0 <= now - s.observed_at <= MAX_AGE_SECONDS:
            reasons.append("stale_observation")
        if s.busy is not False:
            reasons.append("device_busy_or_unknown")
        if s.role not in roles:
            reasons.append("role_not_eligible")
        if not valid_names(s.capabilities) or not request.required_capabilities <= s.capabilities:
            reasons.append("capabilities_missing_or_unknown")
        if not valid_names(s.projects) or request.project not in s.projects:
            reasons.append("project_unavailable_or_unknown")
        if not valid_names(s.permitted_operations) or request.operation not in s.permitted_operations:
            reasons.append("operation_not_authorized")
        if reasons:
            excluded[node] = reasons
        else:
            candidates.append((roles.index(s.role), node))
    if not candidates:
        return {"status": "blocked", "reason": "no_eligible_device", "target_id": None, "excluded": excluded}
    candidates.sort()
    best = [node for rank, node in candidates if rank == candidates[0][0]]
    if len(best) != 1:
        return {"status": "blocked", "reason": "ambiguous_target", "target_id": None, "candidates": best, "excluded": excluded}
    return {"status": "selected", "target_id": best[0], "operation": request.operation,
            "project": request.project, "excluded": excluded, "execution_authorized": False}
