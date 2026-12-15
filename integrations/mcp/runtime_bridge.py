"""Typed interface to A2/A8's authoritative runtime; no scheduler or persistence here.
The trusted controller supplies the backend and authorization callback. The backend
must atomically enforce ownership, idempotency, quota and durable event replay.
Not registered in a public/remote MCP catalog until A2/A8/A9 qualification.
"""
import uuid
from typing import Protocol

class RuntimeBackend(Protocol):
    def submit(self, principal, project, request): ...
    def status(self, principal, project, run_id): ...
    def events(self, principal, project, run_id, after, limit): ...
    def artifacts(self, principal, project, run_id, after, limit): ...
    def cancel(self, principal, project, run_id): ...

class RuntimeBridge:
    def __init__(self, backend, authorize):
        self._backend = backend
        self._authorize = authorize

    def _check(self, principal, project, operation, target):
        if self._backend is None or self._authorize(principal, project, operation, target) is not True:
            raise PermissionError("runtime operation unavailable")

    @staticmethod
    def _run_id(value):
        if not isinstance(value, str) or str(uuid.UUID(value)) != value:
            raise ValueError("canonical run UUID required")
        return value

    def submit(self, principal, project, request):
        legacy = {"workflow_id","definition_digest","idempotency_key","inputs"}
        bound = legacy | {"workflow_version","input_digest"}
        if type(request) is not dict or set(request) not in (legacy, bound):
            raise ValueError("invalid submission fields")
        import re
        if not isinstance(request["workflow_id"], str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", request["workflow_id"]):
            raise ValueError("invalid workflow")
        if not isinstance(request["definition_digest"], str) or not re.fullmatch(r"[a-f0-9]{64}", request["definition_digest"]):
            raise ValueError("invalid definition digest")
        if not isinstance(request["idempotency_key"], str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", request["idempotency_key"]):
            raise ValueError("invalid idempotency key")
        import json
        if type(request["inputs"]) is not dict or len(json.dumps(request["inputs"], allow_nan=False).encode("utf-8")) > 32768:
            raise ValueError("invalid bounded inputs")
        if set(request) == bound:
            if not isinstance(request["workflow_version"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", request["workflow_version"]):
                raise ValueError("invalid workflow version")
            if not isinstance(request["input_digest"], str) or not re.fullmatch(r"[a-f0-9]{64}", request["input_digest"]):
                raise ValueError("invalid input digest")
        # The policy target is the complete canonical request, never just workflow_id.
        # Keep the four-field legacy fixture contract for existing local tests;
        # the commissioned backend requires the explicit six-field contract.
        from hashlib import sha256
        canonical = json.dumps(request, sort_keys=True, separators=(",",":"), ensure_ascii=True, allow_nan=False)
        self._check(principal, project, "submit", sha256(canonical.encode()).hexdigest())
        return self._backend.submit(principal, project, request)

    def status(self, principal, project, run_id):
        run_id = self._run_id(run_id)
        self._check(principal, project, "status", run_id)
        return self._backend.status(principal, project, run_id)

    def _page(self, operation, principal, project, run_id, after, limit):
        run_id = self._run_id(run_id)
        if type(after) is not int or not 0 <= after <= 2**63-1 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("invalid cursor or limit")
        self._check(principal, project, operation, run_id)
        return getattr(self._backend, operation)(principal, project, run_id, after, limit)

    def events(self, principal, project, run_id, after=0, limit=50):
        return self._page("events", principal, project, run_id, after, limit)

    def artifacts(self, principal, project, run_id, after=0, limit=50):
        return self._page("artifacts", principal, project, run_id, after, limit)

    def cancel(self, principal, project, run_id):
        run_id = self._run_id(run_id)
        self._check(principal, project, "cancel", run_id)
        # Return the authoritative request state; never infer termination.
        return self._backend.cancel(principal, project, run_id)
