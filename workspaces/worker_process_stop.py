"""A3 C003: exact owned-turn stop through A2's existing Gateway supervisor.

Local trusted composition only. No launch, network listener, PID input, new
scheduler or authority issuance. The A8 controller must serialize canonical
binding/fence changes with this call, and A4 must authenticate stop authority.
"""
from dataclasses import dataclass
import re
import uuid

ACTIVE = frozenset({"queued", "running"})
TERMINAL = frozenset({"completed", "completed_model_unverified", "failed", "blocked", "cancelled"})


def _uuid(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("invalid identity")
    return value


@dataclass(frozen=True)
class OwnedTurn:
    device_id: str
    project_id: str
    run_id: str
    fence: str
    session_id: str
    turn_id: str
    task_id: str

    def validate(self):
        for value in (self.device_id, self.run_id, self.session_id, self.turn_id, self.task_id):
            _uuid(value)
        if not isinstance(self.project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.project_id):
            raise ValueError("invalid project")
        if not isinstance(self.fence, str) or not re.fullmatch(r"[a-f0-9]{32}", self.fence):
            raise ValueError("invalid canonical fence")
        return self


class OwnedGatewayStop:
    """Bridge only to A2's existing exact-task backend; never cancel latest turn.

    resolve is a trusted canonical A8 lookup, not request data. stop_authorize
    is independent of execute policy. quiescent must independently attest the
    exact owned process tree has stopped; a terminal JSON record is insufficient.
    All callbacks are supplied locally by the reviewed composition root.
    """
    def __init__(self, adapter, resolve, stop_authorize, quiescent):
        self.adapter = adapter
        self.resolve = resolve
        self.stop_authorize = stop_authorize
        self.quiescent = quiescent

    def _binding(self, run, fence, operation):
        _uuid(run)
        if not isinstance(fence, str) or not re.fullmatch(r"[a-f0-9]{32}", fence):
            raise ValueError("invalid fence")
        try:
            b = self.resolve(run, fence)
            if not isinstance(b, OwnedTurn) or (b.run_id, b.fence) != (run, fence):
                raise PermissionError("canonical binding mismatch")
            b.validate()
            if self.stop_authorize(b, operation) is not True:
                raise PermissionError("independent stop denied")
        except Exception as exc:
            raise PermissionError("stop authority or binding unverified") from exc
        return b

    def _exact(self, db, b):
        row = db.execute(
            """SELECT t.task,t.session,s.provider,s.scope,s.model
               FROM turns t JOIN sessions s ON s.id=t.session WHERE t.id=?""",
            (b.turn_id,)).fetchone()
        if row is None or (row["task"],row["session"]) != (b.task_id,b.session_id):
            raise PermissionError("A2 exact task binding mismatch")
        return row

    def _status(self, b, row):
        raw = self.adapter.backend.status(b.task_id)
        if (raw.get("task_id"),raw.get("provider"),raw.get("scope"),raw.get("requested_model")) != (
            b.task_id,row["provider"],row["scope"],row["model"]):
            raise PermissionError("supervisor task identity mismatch")
        if raw.get("status") not in ACTIVE | TERMINAL:
            raise ValueError("unknown supervisor state")
        return raw["status"]

    def request_stop(self, run, fence):
        b = self._binding(run,fence,"cancel")
        with self.adapter.tx() as db:
            row = self._exact(db,b)
            try:
                state = self._status(b,row)
                if state in TERMINAL:
                    return {"state":"terminal_unverified","confirmed":False}
                # Reuse the existing task-specific cancellation marker.
                # Runtime.collect_output owns the child and performs TERM/KILL.
                receipt = self.adapter.backend.cancel(b.task_id)
                if receipt.get("task_id") != b.task_id:
                    raise ValueError("cancel receipt mismatch")
                if receipt.get("status") == "cancellation_requested":
                    return {"state":"cancel_requested","confirmed":False}
                return {"state":"outcome_unknown","confirmed":False}
            except PermissionError:
                raise
            except Exception:
                return {"state":"outcome_unknown","confirmed":False}

    def confirm_stop(self, run, fence):
        b = self._binding(run,fence,"observe_stop")
        with self.adapter.tx() as db:
            row = self._exact(db,b)
            try:
                state = self._status(b,row)
                if state in ACTIVE:
                    return {"state":"cancel_requested","confirmed":False}
                if state == "cancelled" and self.quiescent(b) is True:
                    return {"state":"canceled","confirmed":True}
            except PermissionError:
                raise
            except Exception:
                pass
            # A8/A6 must keep the reservation until independent proof.
            return {"state":"outcome_unknown","confirmed":False}
