"""Controller-owned health observations. No networking, auth or task dispatch.

Call only from an authenticated transport adapter. Controller clock and
configured permissions are authoritative; device-provided time is ignored.
"""
from dataclasses import dataclass
from math import isfinite
from threading import RLock
import secrets
import time
import uuid

ROLES = {"home-server", "mobility", "windows-worker", "disaster-recovery", "storage"}
OPERATIONS = {"development", "model-inference", "backup", "diagnostics"}
MAX_AGE = 60
PROBE_TTL = 15


def node_id(value):
    return str(uuid.UUID(value))


def names(values):
    if not isinstance(values, (list, tuple, frozenset)) or len(values) > 500:
        raise ValueError("invalid names")
    if any(not isinstance(x, str) or not 0 < len(x) <= 120 or x.strip() != x or x in (".", "..") or any(c in x for c in "/\\:\x00") for x in values):
        raise ValueError("invalid name")
    return frozenset(values)


@dataclass(frozen=True)
class Registration:
    node_id: str
    role: str
    permitted_operations: frozenset


class HealthRegistry:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = RLock()
        self.registrations = {}
        self.pending = {}
        self.observations = {}
        self.busy = {}
        self.last_time = None

    def _now(self):
        t = self.clock()
        if type(t) not in (int, float) or not isfinite(t):
            raise ValueError("invalid controller clock")
        if self.last_time is not None and t < self.last_time:
            self.pending.clear()
            self.observations.clear()
        self.last_time = t
        return t

    def register(self, registration):
        if not isinstance(registration, Registration):
            raise ValueError("invalid registration")
        node = node_id(registration.node_id)
        ops = names(registration.permitted_operations)
        if registration.role not in ROLES or not ops <= OPERATIONS:
            raise ValueError("invalid role or operations")
        with self.lock:
            if node in self.registrations:
                raise ValueError("duplicate registration")
            self.registrations[node] = Registration(node, registration.role, ops)
            self.busy[node] = None

    def set_busy(self, target, busy):
        if busy is not None and type(busy) is not bool:
            raise ValueError("invalid busy state")
        with self.lock:
            self.busy[self._registered(target)] = busy

    def _registered(self, target):
        node = node_id(target)
        if node not in self.registrations:
            raise ValueError("unregistered device")
        return node

    def begin_probe(self, target):
        with self.lock:
            node = self._registered(target)
            t = self._now()
            token = secrets.token_urlsafe(24)
            self.pending[node] = (token, t)
            return token

    def accept_probe(self, target, token, response, *, authenticated_peer_id):
        """Peer identity must be supplied by the trusted transport, not response."""
        with self.lock:
            node = self._registered(target)
            t = self._now()
            pending = self.pending.get(node)
            if node_id(authenticated_peer_id) != node or not pending or token != pending[0] or not 0 <= t-pending[1] <= PROBE_TTL:
                raise ValueError("probe not authenticated, current or outstanding")
            # Consume before parsing: invalid response cannot be retried or replayed.
            self.pending.pop(node)
            self.observations.pop(node, None)
            if not isinstance(response, dict) or node_id(response.get("node_id")) != node or response.get("role") != self.registrations[node].role:
                raise ValueError("device identity or role mismatch")
            caps = names(response.get("capabilities"))
            projects = names(response.get("projects"))
            load = response.get("load_per_cpu")
            if load is not None and (type(load) not in (int, float) or not isfinite(load) or load < 0):
                raise ValueError("invalid load metric")
            self.observations[node] = {"observed_at": t, "capabilities": caps, "projects": projects, "load_per_cpu": load, "connected": True}

    def disconnect(self, target):
        with self.lock:
            node = self._registered(target)
            self.pending.pop(node, None)
            self.observations[node] = {"observed_at": self._now(), "connected": False}
            self.busy[node] = None

    def _state(self, node, t):
        obs = self.observations.get(node)
        if not obs:
            return "unknown"
        if not obs["connected"]:
            return "disconnected"
        if not 0 <= t-obs["observed_at"] <= MAX_AGE:
            return "stale"
        if self.busy[node] is True:
            return "busy"
        if self.busy[node] is None:
            return "busy_unknown"
        return "ready"

    def status(self):
        with self.lock:
            t = self._now()
            return [{"node_id": n, "role": reg.role, "state": self._state(n, t),
                     "age_seconds": t-self.observations[n]["observed_at"] if n in self.observations else None,
                     "load_per_cpu": self.observations.get(n, {}).get("load_per_cpu"),
                     "sleep_verified": False} for n, reg in sorted(self.registrations.items())]

    def route(self, request, router):
        """Use router module and same monotonic clock for a consistent decision."""
        with self.lock:
            t = self._now()
            rows = []
            for n, reg in self.registrations.items():
                obs = self.observations.get(n, {})
                fresh = self._state(n, t) in ("ready", "busy", "busy_unknown")
                rows.append(router.Snapshot(n, reg.role, obs.get("observed_at", t), fresh, fresh,
                                            obs.get("capabilities", frozenset()), obs.get("projects", frozenset()),
                                            reg.permitted_operations, self.busy[n]))
            return router.route(request, rows, now=t)
