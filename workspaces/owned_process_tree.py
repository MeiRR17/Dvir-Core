"""C005 narrow POSIX group-stop primitive for the existing supervisors.

Only a live Popen handle created with start_new_session=True, exclusively
owned by the calling supervisor. Never signal a persisted PID. A group proof
is NOT a containment proof: descendants can leave the group. Native release
requires independent containment evidence; unsupported or lost handles deny.
"""
from dataclasses import dataclass
import os
import signal
import subprocess
import time


class Unconfirmed(RuntimeError):
    pass


@dataclass(frozen=True)
class GroupExit:
    returncode: int
    escalated: bool


class OwnedProcessGroup:
    def __init__(self, child):
        if not isinstance(child, subprocess.Popen):
            raise TypeError("exclusive Popen handle required")
        self.child = child
        self._exit = None
        if not all(hasattr(os, k) for k in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT")):
            raise Unconfirmed("non-reaping wait unsupported")
        # Acquire ownership once, while the kernel still exposes a live
        # dedicated session leader. An already-exited initial child is
        # deliberately unknown; a supervisor must acquire before it exits.
        if self._waitable_exit():
            raise Unconfirmed("leader exited before group ownership acquired")
        try:
            pgid = os.getpgid(child.pid)
            sid = os.getsid(child.pid)
        except OSError as exc:
            raise Unconfirmed("live group ownership unavailable") from exc
        if pgid != child.pid or sid != child.pid or pgid == os.getpgrp():
            raise Unconfirmed("not a dedicated session and process group")
        self._pgid = pgid
        self._anchor()

    @property
    def group_exit(self):
        return self._exit

    def _waitable_exit(self):
        # A successful non-reaping wait is proof of the exact direct-child
        # relationship, not just a number in a process table. Do not reap.
        if self.child.returncode is not None:
            raise Unconfirmed("leader already reaped")
        try:
            info = os.waitid(os.P_PID, self.child.pid,
                             os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except (OSError, ValueError) as exc:
            raise Unconfirmed("owned child no longer waitable") from exc
        if info is None or info.si_pid == 0:
            return False
        if (info.si_pid != self.child.pid or info.si_code not in
                (os.CLD_EXITED, os.CLD_KILLED, os.CLD_DUMPED)):
            raise Unconfirmed("unexpected child observation")
        return True

    def _anchor(self):
        # On Darwin a zombie is waitable but getpgid/getsid can return ESRCH.
        # The previously verified dedicated group ID stays protected by the
        # unreaped child. Never reconstruct it from a persisted PID.
        if self._waitable_exit():
            return True
        try:
            pgid = os.getpgid(self.child.pid)
            sid = os.getsid(self.child.pid)
        except ProcessLookupError as exc:
            # Exit may race the live lookup. Require fresh kernel proof.
            # Darwin can transiently hide the exiting leader before waitid
            # publishes the exit. Require the same unreaped child proof;
            # bounded retry is observation only, never a numeric-PID fallback.
            until = time.monotonic() + .25
            while time.monotonic() < until:
                if self._waitable_exit():
                    return True
                time.sleep(.005)
            raise Unconfirmed("live leader identity unavailable") from exc
        except OSError as exc:
            raise Unconfirmed("live group lookup failed") from exc
        if pgid != self._pgid or sid != self._pgid:
            raise Unconfirmed("owned group identity changed")
        return self._waitable_exit()

    def leader_exited(self):
        if self._exit is not None:
            return True
        return self._anchor()

    def _live_members(self):
        self._anchor()
        try:
            output = subprocess.run(["/bin/ps", "-axo", "pid=,pgid=,stat="],
                        check=True, capture_output=True, text=True, timeout=3,
                        env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}).stdout
            members = {}
            for line in output.splitlines():
                if not line.strip(): continue
                pid, group, state = line.split()
                if int(group) == self._pgid:
                    members[int(pid)] = state
            # Darwin can omit a zombie or show it outside its former group.
            # A missing live leader is unknown; a missing exited leader is
            # allowed ONLY with a fresh non-reaping kernel exit observation.
            exited = self._anchor()
            state = members.get(self.child.pid)
            if not exited and (state is None or state.startswith("Z")):
                raise Unconfirmed("live leader missing from process snapshot")
            # Snapshot may predate a concurrent exit; count it as live
            # conservatively until a subsequent snapshot confirms drainage.
            return {pid for pid,state in members.items() if not state.startswith("Z")}
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise Unconfirmed("group observation failed") from exc

    def _signal(self, sig):
        self._anchor()
        try:
            os.killpg(self._pgid, sig)
        except ProcessLookupError:
            # No assumption of quiescence; verify again.
            pass
        except OSError as exc:
            raise Unconfirmed("group signal failed") from exc

    def _drained(self, seconds):
        deadline = time.monotonic() + seconds
        while True:
            if self._anchor() and not self._live_members() and not self._live_members():
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(.025)

    def stop(self, *, grace=1.0, kill_timeout=5.0):
        """Stop same-group descendants even when the leader exits first.

        Reap the leader only after observed group drainage. Unknown retains
        the reservation; caller must not poll/reap then retry a numeric PID.
        """
        if self._exit is not None:
            return self._exit
        if not 0 <= grace <= 5 or not 0 < kill_timeout <= 10:
            raise ValueError("invalid bounded stop timeout")
        escalated = False
        if not self._drained(0):
            self._signal(signal.SIGTERM)
            if not self._drained(grace):
                escalated = True
                self._signal(signal.SIGKILL)
                if not self._drained(kill_timeout):
                    raise Unconfirmed("process group not confirmed drained")
        # Re-check the direct-child anchor immediately before the sole reap.
        if not self._anchor():
            raise Unconfirmed("leader exit not confirmed")
        self._exit = GroupExit(self.child.wait(timeout=kill_timeout), escalated)
        return self._exit


# Exact callback fields from baseline A6 CanonicalAdmission and NativeGate.
FIXTURE_KEYS = ("run", "fence", "engine", "task", "lease", "worker", "provider")
NATIVE_KEYS = ("run_id", "fence", "device_id", "project", "worker", "lease",
               "provider", "session_id", "turn_id", "native_task")
FIXTURE_TERMINAL = frozenset({"succeeded","failed","canceled"})
NATIVE_TERMINAL = frozenset({"completed","completed_model_unverified","failed","blocked","cancelled"})


class TerminalVerifier:
    """Local callback for A6; must be bound at launch by trusted composition.

    canonical_binding and independent_containment are trusted local inputs.
    The latter must attest no descendants could escape the owned group, or
    independently verify the complete stronger containment domain ended.
    Do not accept request booleans, process names, PID files or terminal JSON.
    A lost supervisor handle/proof after restart is unknown, not releasable.
    """
    def __init__(self, canonical_binding, group, independent_containment, *, native=False):
        if type(native) is not bool or not isinstance(group, OwnedProcessGroup):
            raise TypeError("exact owned group required")
        self.keys = NATIVE_KEYS if native else FIXTURE_KEYS
        self.binding = tuple(canonical_binding[k] for k in self.keys)
        if any(not isinstance(v,str) or not v for v in self.binding):
            raise ValueError("incomplete canonical binding")
        if canonical_binding["provider"] != ("codex" if native else "fixture"):
            raise ValueError("wrong execution domain")
        self.group = group
        self.independent_containment = independent_containment
        self.native = native

    def __call__(self, row):
        try:
            if self.group.group_exit is None:
                return False
            if tuple(row[k] for k in self.keys) != self.binding:
                return False
            if row["terminal_state"] not in (NATIVE_TERMINAL if self.native else FIXTURE_TERMINAL):
                return False
            if self.native and row["turn"] != row["turn_id"]:
                return False
            # Pass immutable, exact binding only; never allow caller-supplied
            # fields to substitute for containment proof.
            return self.independent_containment(dict(zip(self.keys,self.binding))) is True
        except Exception:
            return False
