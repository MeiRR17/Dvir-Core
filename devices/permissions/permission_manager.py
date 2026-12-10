"""Local controller authorization ledger. No transport, shell or automatic grant.

Only trusted owner-side code may create/revoke grants. This is not an OS
sandbox or protection against another process running as the same user.
"""
import hashlib
import json
import math
import os
import pathlib
import re
import sqlite3
import uuid
from dataclasses import asdict, dataclass

ACTIONS = {"diagnostics": {"checkout.inspect"}, "development": {"project.test", "project.edit"},
           "model-inference": {"model.run"}, "backup": {"backup.create"}}
MAX_TTL = 3600


def valid_time(t):
    return type(t) in (int, float) and math.isfinite(t)


@dataclass(frozen=True)
class Scope:
    node_id: str
    project: str
    operation: str
    action: str
    plan_hash: str

    def canonical(self):
        if not isinstance(self.node_id, str):
            raise ValueError("invalid device ID")
        node = str(uuid.UUID(self.node_id))
        if not isinstance(self.project, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,119}", self.project) or self.project.strip() != self.project:
            raise ValueError("invalid project")
        if not isinstance(self.operation, str) or not isinstance(self.action, str) or self.action not in ACTIONS.get(self.operation, set()):
            raise ValueError("unsupported operation/action")
        if not isinstance(self.plan_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", self.plan_hash):
            raise ValueError("invalid plan hash")
        return json.dumps({**asdict(self), "node_id": node}, sort_keys=True, separators=(",", ":"))


class Ledger:
    def __init__(self, directory):
        root = pathlib.Path(directory)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.is_symlink() or root.stat().st_mode & 0o077:
            raise ValueError("private non-symlink state directory required")
        self.path = root / "permissions.sqlite3"
        if self.path.is_symlink():
            raise ValueError("symlink database rejected")
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        os.close(fd)
        if self.path.stat().st_mode & 0o077:
            raise ValueError("private database required")
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS grants (id TEXT PRIMARY KEY, scope TEXT NOT NULL, issued REAL NOT NULL, expires REAL NOT NULL, state TEXT NOT NULL, approval TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def issue(self, scope, *, now, ttl, owner_approval):
        # Approval is an owner-side record, not proof of human identity.
        encoded = scope.canonical()
        if not valid_time(now) or type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
            raise ValueError("invalid grant time")
        if not isinstance(owner_approval, str) or not owner_approval.strip() or len(owner_approval) > 1000:
            raise ValueError("explicit owner approval record required")
        grant = str(uuid.uuid4())
        with self._connect() as db:
            db.execute("INSERT INTO grants VALUES (?, ?, ?, ?, 'active', ?)", (grant, encoded, now, now+ttl, owner_approval))
        return grant

    def revoke(self, grant):
        with self._connect() as db:
            return db.execute("UPDATE grants SET state='revoked' WHERE id=? AND state='active'", (str(uuid.UUID(grant)),)).rowcount == 1

    def authorize_once(self, grant, scope, *, now):
        """Atomically consume exactly matching, unexpired grant. Not dispatch."""
        encoded = scope.canonical()
        if not valid_time(now):
            raise ValueError("invalid controller time")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("UPDATE grants SET state='consumed' WHERE id=? AND scope=? AND state='active' AND issued<=? AND expires>?", (str(uuid.UUID(grant)), encoded, now, now)).rowcount
        return {"authorized": count == 1, "scope_digest": hashlib.sha256(encoded.encode()).hexdigest(), "execution_dispatched": False}
