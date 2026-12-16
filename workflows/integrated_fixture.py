"""C002 local-only composition of A2, A6 and A9 behind the canonical A8 run.

The only provider implementation here is a deterministic, durable fake. Synthetic
router observations and fixture grants are NOT account facts or dispatch permits.
Never import ExistingGateway or bind this module to a real provider.
"""
import contextlib
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import sys
import time
import uuid

from .contract import digest
from .ledger import event, guarded, policy_denial

REPO = Path(__file__).resolve().parents[1]
POLICY_SOURCE_PIN = "e9a35dcac650e945e7e45072269c867bd7808bb3"
MODEL = "synthetic-codex-not-a-provider"
ACTIVE = {"dispatching", "submitted", "queued", "running", "cancel_requested", "outcome_unknown"}
TERMINAL = {"completed", "failed", "blocked", "cancelled", "completed_model_unverified"}

class Uncertain(RuntimeError):
    pass

def _peer_modules():
    # A9 uses legacy top-level imports from its own directory.
    for name in ("workspaces", "gateway", "dashboard"):
        path = str(REPO / name)
        if path not in sys.path:
            sys.path.insert(0, path)
    import a2_runtime_adapter as a2
    import resource_intelligence as a6
    import qualification_policy as a9
    import registry, broker, bindings, plans
    return a2, a6, a9, registry, broker, bindings, plans

def task_id(run):
    return str(uuid.uuid5(uuid.UUID(run), "execute"))

def link(db, run):
    return db.execute("SELECT * FROM integration_links WHERE run_id=?", (run,)).fetchone()

def current(db, run, token, *, allow_cancel=False):
    row = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
    states = ("running", "pause_requested", "cancel_requested") if allow_cancel else ("running", "pause_requested")
    if row is None or row["token"] != token or row["state"] not in states:
        raise Uncertain("stale execution fence or stopped run")
    if not allow_cancel:
        denied=policy_denial(db,run)
        if denied: raise Uncertain(denied)
        l=link(db,run)
        if l and l["policy_digest"] is not None and l["stop_requested"]:
            raise Uncertain("fixture stop requested after admission")
    if not allow_cancel and time.time() >= row["deadline"]:
        raise Uncertain("deadline elapsed")
    return row

def mark(ledger, run, token, kind, *, allow_cancel=False, **updates):
    allowed = {"phase", "session_id", "turn_id", "provider_task_id", "lease_id",
               "policy_digest", "provider_state", "provider_cursor", "result_digest", "release_state", "resource_contract"}
    if not updates or not set(updates) <= allowed:
        raise ValueError("invalid link update")
    with ledger.tx() as db:
        current(db, run, token, allow_cancel=allow_cancel)
        db.execute("UPDATE integration_links SET " + ",".join(k+"=?" for k in updates) +
                   " WHERE run_id=?", (*updates.values(), run))
        event(db, run, kind, {k:v for k,v in updates.items() if k != "lease_id"})

@contextlib.contextmanager
def run_lock(ledger, run):
    path = ledger.root / ("integrated-" + str(uuid.UUID(run)) + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise PermissionError("private lock required")
        end = time.monotonic() + 3
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise Uncertain("previous integrated worker not quiescent")
                time.sleep(.03)
        yield

def _policy_probe(ledger, run, row, stopped):
    _, _, q, registry, broker, bindings, plans = _peer_modules()
    # Per-run disposable policy journal; the authoritative workflow ID and
    # approval receipt are linked in the canonical ledger, not a second queue.
    path = ledger.root / ("policy-" + run + ".sqlite3")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    db = sqlite3.connect(path)
    try:
        registry.migrate(db)
        q.install_fixture_audit(db)
        pid = registry.import_catalog(db,"c002-fixture",[{"source_key":run,"display_name":"Synthetic workflow"}])[run]
        dev = str(uuid.uuid5(uuid.UUID(run), "fixture-device"))
        tid = task_id(run)
        approval = digest([run, tid, row["definition_digest"], row["request_digest"], "project.test", "fixture-only"])
        rev = plans.import_draft(db,pid,[{"id":tid,"title":"Synthetic adapter test",
            "depends_on":[],"acceptance":"fixed synthetic output","rollback":"hold"}],source_ref=approval)
        plans.approve(db,pid,rev,approval_ref=approval)
        plans.activate(db,pid,rev,expected_base=None)
        bindings.confirm(db,pid,"repository","github.com","repo-fixture",evidence_ref=approval)
        bindings.confirm(db,pid,"checkout",dev,"checkout-fixture",evidence_ref=approval)
        args = {"profile":"unit"}
        scope = broker.Scope(pid,rev,tid,"repo-fixture","workstream/fixture",dev,
                             "checkout-fixture","project.test",broker.arguments_digest(args))
        now = time.time()
        pin = digest(["fixture.project.test", "v1"])
        env = q.Envelope(pid,"repo-fixture","checkout-fixture","workstream/fixture",rev,
                         "A8","fixture-worker",dev,"developer",2,(tid,),
                         (("project.test",pin),),broker._hash(approval),now,now+60,30,1,"synthetic")
        principal = q.Principal("A8","fixture-worker",dev,"developer",True)
        obs = q.Observation(now,0,10,0,0,"not_required",pin,"synthetic",stopped)
        grant = broker.issue(db,scope,owner_approval_ref=approval,now=now,ttl=60)
        outcome = q.authorize_fixture(db,grant,env,principal,scope,args,obs,now=now,
                    protected_branches=frozenset({"main","master","feature/macos-maintenance"}),
                    enrolled_devices={dev},code_sha=POLICY_SOURCE_PIN)
        # This proof authorizes a local qualification only. It NEVER admits
        # provider inference (A9 deliberately returns execution_dispatched=False).
        if outcome != {"authorized":True,"reason":"EXACT_SCOPE_CONSUMED","execution_dispatched":False}:
            raise PermissionError(outcome["reason"])
        return approval
    finally:
        db.close()

def canonical_available():
    return (REPO/"dashboard/resource_final_admission.py").is_file()

def canonical_gate(ledger,db,run,token):
    """A6 C003 port, exclusively on caller's canonical transaction."""
    from dashboard.resource_final_admission import CanonicalAdmission
    observed=time.time()
    def registry():
        return {"schema_version":"resource-intelligence.v1","workers":[{
            "id":"fixture-worker","authorized":True,"available":True,
            "observed_at":observed,"capabilities":["fixture"],"data_classes":["synthetic"],
            "disk_free_bytes":100*1024**3,"memory_free_percent":90,"cpu_busy_percent":1}],
            "providers":[],"approvals":[]}
    def authorize(op,ctx):
        r=current(db,run,token)
        l=link(db,run)
        return op=="fixture_dispatch" and ctx=={
            "project":"fixture","worker":"fixture-worker","definition_digest":r["definition_digest"],
            "run_id":run,"task_id":l["task_id"],"request_digest":r["request_digest"],
            "fence":token,"engine_ref":r["engine_ref"]}
    return CanonicalAdmission(ledger.path,registry,lambda:{"schema_version":"usage.v1","observations":[]},authorize)

def assert_canonical(ledger,db,run,token):
    l=link(db,run)
    if not l or l["resource_contract"]!="a6-canonical-v1" or l["release_state"]!="reserved":
        raise PermissionError("canonical reservation required")
    if l["task_id"]!=task_id(run):
        raise PermissionError("canonical task identity mismatch")
    r=current(db,run,token)
    return canonical_gate(ledger,db,run,token).assert_fixture_in_transaction(db,run,token,r["engine_ref"])

def reserve_canonical(ledger,db,run,token,engine):
    return canonical_gate(ledger,db,run,token).reserve_fixture_in_transaction(
        db,run,token,engine,"fixture-worker")

def settle_canonical(ledger,db,run,token,engine,*,terminal_verify):
    # A6 verifies exact binding + fixture terminal evidence. No native process
    # attestation is inferred from this synthetic worker's state.
    l=link(db,run)
    def verify(b):
        if not (callable(terminal_verify) and terminal_verify(b) is True and b["run"]==run and b["fence"]==token
                and b["engine"]==engine and b["task"]==task_id(run) and b["lease"]==l["lease_id"]):
            return False
        syn=db.execute("SELECT state FROM synthetic_tasks WHERE run_id=? AND task_id=?",(run,b["task"])).fetchone()
        if syn is None:
            return b["native_task"] is None and b["turn"] is None and l["provider_task_id"] is None
        return (syn[0] in TERMINAL and l["provider_state"]==syn[0] and
                b["native_task"]==l["provider_task_id"]==b["task"] and
                b["turn"] is not None and b["turn"]==l["turn_id"])
    return canonical_gate(ledger,db,run,token).settle_fixture_in_transaction(db,run,token,engine,verify)

class SyntheticProvider:
    """Only durable local test records; no executable, SDK, HTTP or credentials."""
    def __init__(self, ledger, run, token):
        self.ledger,self.run,self.token = ledger,run,token

    def capabilities(self):
        return {"fixture":True,"transport":"local-synthetic","project_execution":False}

    def model(self, provider):
        if provider != "codex":
            raise PermissionError("fixture alias only")
        return MODEL

    def admission(self, provider):
        with self.ledger.tx() as db:
            row = current(db,self.run,self.token)
            assert_canonical(self.ledger,db,self.run,self.token)
            l = link(db,self.run)
            lease = db.execute("SELECT state FROM leases WHERE task=? AND lease=?",
                               (task_id(self.run),l["lease_id"])).fetchone()
            return (provider=="codex" and row["state"] in ("running","pause_requested")
                    and l["policy_digest"] is not None and l["stop_requested"]==0
                    and l["phase"] in ("session_ready","submitted") and lease is not None
                    and lease[0]=="reserved")

    def submit(self, provider, prompt, reason, scope, effort, previous):
        if provider!="codex" or scope!="synthetic" or previous is not None:
            raise PermissionError("fixed synthetic action only")
        with self.ledger.tx() as db:
            row=current(db,self.run,self.token)
            assert_canonical(self.ledger,db,self.run,self.token)
            if prompt!=row["goal"] or reason!="C002 synthetic fixture":
                raise PermissionError("exact fixture request mismatch")
            l = link(db,self.run)
            lease = db.execute("SELECT state FROM leases WHERE task=? AND lease=?",
                               (task_id(self.run),l["lease_id"])).fetchone()
            if not l["policy_digest"] or l["stop_requested"] or l["phase"]!="session_ready" or not lease or lease[0]!="reserved":
                raise PermissionError("fixture admission missing")
            tid = task_id(self.run)
            if db.execute("SELECT 1 FROM synthetic_tasks WHERE task_id=?",(tid,)).fetchone():
                # A2 must reconcile its durable intent, not send again.
                raise Uncertain("duplicate provider submission")
            db.execute("INSERT INTO synthetic_tasks VALUES(?,?,?,?,?)",
                       (tid,self.run,str(uuid.uuid5(uuid.UUID(self.run),"native-fixture")),time.time(),"running"))
            event(db,self.run,"synthetic_provider_submitted",{"task_id":tid})
            lost_ack=l["fault"]=="lost_ack"
        if lost_ack:
            # Explicit isolated fault injection, never a real provider call.
            raise TimeoutError("synthetic lost acknowledgement")
        return {"task_id":tid,"provider":"codex"}

    def status(self, tid):
        with self.ledger.tx() as db:
            current(db,self.run,self.token,allow_cancel=True)
            row=db.execute("SELECT * FROM synthetic_tasks WHERE task_id=? AND run_id=?",(tid,self.run)).fetchone()
            if row is None:
                raise ValueError("unknown synthetic task")
            state=row["state"]
            if state=="running" and time.time()-row["created"]>=2.0:
                state="completed"
                db.execute("UPDATE synthetic_tasks SET state=? WHERE task_id=?",(state,tid))
            return {"task_id":tid,"provider":"codex","scope":"synthetic","requested_model":MODEL,
                    "session_id":row["native_session"],"observed_models":[MODEL],"status":state}

    def cancel(self, tid):
        with self.ledger.tx() as db:
            current(db,self.run,self.token,allow_cancel=True)
            db.execute("UPDATE synthetic_tasks SET state='cancelled' WHERE task_id=? AND run_id=? AND state='running'",
                       (tid,self.run))
            event(db,self.run,"synthetic_cancel_requested",{"task_id":tid})
        return {"status":"cancellation_requested","task_id":tid}

    def output(self, tid, offset):
        if self.status(tid)["status"]!="completed":
            raise Uncertain("unconfirmed output")
        return {"output":"Synthetic draft from A2 fixture"[offset:]}

def _adapter(ledger, run, token):
    a2, _, *_ = _peer_modules()
    return a2.RuntimeAdapter(ledger.root/("agent-"+run), SyntheticProvider(ledger,run,token))

def _replay(ledger, run, token, adapter, sid):
    with ledger.connection() as db:
        cursor = link(db,run)["provider_cursor"]
    page = adapter.events(sid,cursor)
    if not page["events"]:
        return
    with ledger.tx() as db:
        current(db,run,token,allow_cancel=True)
        old=link(db,run)["provider_cursor"]
        for item in page["events"]:
            if item["seq"]>old:
                event(db,run,"agent_observation",{"task_id":task_id(run),"agent_seq":item["seq"],
                      "turn_id":item["turn"],"state":item["state"]})
                old=item["seq"]
        db.execute("UPDATE integration_links SET provider_cursor=? WHERE run_id=?",(old,run))

def _release(ledger, run, token, *, terminal):
    if terminal not in TERMINAL and terminal!="never_submitted":
        raise Uncertain("terminal provider evidence required")
    with ledger.connection() as db:
        l=link(db,run)
        lease=l["lease_id"]
        resource_contract=l["resource_contract"]
        proof=db.execute("SELECT state FROM synthetic_tasks WHERE task_id=? AND run_id=?",(task_id(run),run)).fetchone()
        if terminal=="never_submitted":
            if proof is not None: raise Uncertain("task exists")
        elif proof is None or proof[0]!=terminal:
            raise Uncertain("terminal task evidence mismatch")
    if lease is None:
        return
    if resource_contract=="a6-canonical-v1":
        # The final A8 transaction must settle together with terminal run state.
        return
    raise Uncertain("legacy reservation cannot be settled by canonical runtime")

def _prepare(ledger,run,token,row,l):
    if l["phase"]=="new":
        mark(ledger,run,token,"admission_started",phase="admission_started")
        try:
            approval=_policy_probe(ledger,run,row,bool(l["stop_requested"]))
        except PermissionError:
            mark(ledger,run,token,"policy_fixture_denied",phase="denied")
            raise
        mark(ledger,run,token,"policy_fixture_qualified",policy_digest=approval)
        with ledger.tx() as db:
            assert_canonical(ledger,db,run,token)
        mark(ledger,run,token,"fixture_admission_complete",phase="reserved")

def prepare(ledger,run,token):
    """Guarded launch preflight; same stable lease on a known recovery."""
    with run_lock(ledger,run):
        with ledger.tx() as db:
            row=current(db,run,token)
            assert_canonical(ledger,db,run,token)
            l=link(db,run)
        if l is None:
            raise PermissionError("integrated run required")
        if l["phase"]=="new":
            _prepare(ledger,run,token,row,l)
        elif l["phase"] not in ("reserved","session_ready","submitted","completed"):
            raise Uncertain("unreconciled admission")

def release_completed(ledger,run,token):
    with run_lock(ledger,run):
        _release(ledger,run,token,terminal="completed")

def execute(ledger, run, token, goal):
    with run_lock(ledger,run):
        with ledger.tx() as db:
            row=current(db,run,token)
            assert_canonical(ledger,db,run,token)
            l=link(db,run)
        if l is None:
            raise PermissionError("not an integrated run")
        if l["phase"]=="new":
            raise Uncertain("dispatcher admission not completed")
        if l["phase"]=="reserved":
            mark(ledger,run,token,"agent_session_intent",phase="session_creating")
            a=_adapter(ledger,run,token)
            sid=a.create_session("codex",scope="synthetic",effort="high")
            mark(ledger,run,token,"agent_session_linked",phase="session_ready",session_id=sid)
        with ledger.connection() as db:
            l=link(db,run)
        if l["phase"] not in ("session_ready","submitted","completed"):
            raise Uncertain("incomplete admission/session intent; do not retry blindly")
        a=_adapter(ledger,run,token)
        sid=l["session_id"]
        if l["phase"]=="completed":
            # Dagu checkpoint loss after terminal receipt: reproduce only
            # the verified local output, never re-dispatch.
            result=a.output(sid)["output"]
            with ledger.connection() as db:
                pilot=guarded(db)
            if digest(result)!=l["result_digest"] or l["release_state"] not in (("reserved","released") if pilot else ("released",)):
                raise Uncertain("artifact receipt mismatch")
            return {"goal":goal,"checks":[],"content":result,"task_id":task_id(run)}
        turn=a.reconcile(sid)["turn"]
        if turn is None:
            if l["phase"]!="session_ready":
                raise Uncertain("missing acknowledged turn")
            turn=a.start_turn(sid,goal,"C002 synthetic fixture",task_id(run))
        if turn["task"]!=task_id(run) or turn["session"]!=sid:
            raise Uncertain("missing or mismatched A2 task receipt")
        if l["phase"]=="session_ready":
            with ledger.tx() as db:
                assert_canonical(ledger,db,run,token)
                changed=db.execute("""UPDATE resource_run_bindings SET native_task=?,turn=?,state='submitted'
                    WHERE run=? AND fence=? AND task=? AND state='reserved' AND native_task IS NULL AND turn IS NULL""",
                    (turn["task"],turn["id"],run,token,task_id(run))).rowcount
                if changed!=1: raise Uncertain("resource turn receipt mismatch")
                db.execute("UPDATE integration_links SET phase='submitted',turn_id=?,provider_task_id=?,provider_state=? WHERE run_id=?",
                           (turn["id"],turn["task"],turn["status"],run))
                event(db,run,"agent_turn_linked",{"task_id":task_id(run),"turn_id":turn["id"],"state":turn["status"]})
        end=time.monotonic()+7
        while time.monotonic()<end:
            with ledger.connection() as db:
                current(db,run,token)
            turn=a.reconcile(sid)["turn"]
            with ledger.tx() as db:
                b=assert_canonical(ledger,db,run,token)
                l=link(db,run)
                if (turn["id"],turn["session"],turn["task"])!=(l["turn_id"],l["session_id"],l["provider_task_id"]) or (b["native_task"],b["turn"])!=(turn["task"],turn["id"]):
                    raise Uncertain("turn identity changed")
            _replay(ledger,run,token,a,sid)
            if turn["status"]=="completed":
                result=a.output(sid)["output"]
                if result!="Synthetic draft from A2 fixture":
                    raise Uncertain("fixture output mismatch")
                with ledger.connection() as db:
                    pilot=guarded(db)
                if not pilot:
                    _release(ledger,run,token,terminal="completed")
                mark(ledger,run,token,"agent_artifact_verified",phase="completed",
                     provider_state="completed",result_digest=digest(result))
                return {"goal":goal,"checks":[],"content":result,"task_id":task_id(run)}
            if turn["status"] in TERMINAL:
                _release(ledger,run,token,terminal=turn["status"])
                mark(ledger,run,token,"agent_terminal_failure",phase="denied",provider_state=turn["status"])
                raise PermissionError("fixture agent did not complete")
            if turn["status"]=="outcome_unknown":
                raise Uncertain("A2 outcome unknown")
            time.sleep(.05)
        raise Uncertain("bounded agent observation expired")

def _stop_exact_fixture(ledger,run,token,a,sid,turn):
    """Use the reviewed A3 exact-turn stop port when present; fixture only."""
    from workspaces.worker_process_stop import OwnedGatewayStop, OwnedTurn
    def resolve(r,f):
        with ledger.connection() as db:
            current(db,r,f,allow_cancel=True)
            l=link(db,r)
            return OwnedTurn(str(uuid.uuid5(uuid.UUID(r),"fixture-device")),"fixture",r,f,
                             l["session_id"],l["turn_id"],l["provider_task_id"])
    def stop_authorize(b,op):
        # Only the trusted dispatcher cleanup path calls this helper under
        # run_lock; no execution grant required, no arbitrary task/PID inputs.
        return op in ("cancel","observe_stop") and b==resolve(run,token) and b.task_id==task_id(run)
    def quiescent(b):
        # Synthetic provider has NO child OS process; this proves only its
        # exact local task record stopped. Native A3 needs actual process proof.
        with ledger.connection() as db:
            current(db,run,token,allow_cancel=True)
            p=db.execute("SELECT state FROM synthetic_tasks WHERE run_id=? AND task_id=?",(run,b.task_id)).fetchone()
            return p is not None and p[0]=="cancelled"
    stop=OwnedGatewayStop(a,resolve,stop_authorize,quiescent)
    requested=stop.request_stop(run,token)
    observed=a.reconcile(sid)["turn"]
    if observed["status"]=="cancelled":
        if not stop.confirm_stop(run,token)["confirmed"]:
            raise Uncertain("A3 exact fixture stop unconfirmed")
        with ledger.tx() as db:
            current(db,run,token,allow_cancel=True)
            event(db,run,"a3_fixture_stop_confirmed",{"task_id":task_id(run),"turn_id":turn["id"]})
    elif observed["status"]!="completed":
        raise Uncertain("A3 exact fixture stop unresolved")

def settle(ledger, run, token):
    """After Dagu stops, reconcile/cancel a known local task before releasing.
    Unknown acknowledgement or an incomplete admission intent holds resources.
    """
    with run_lock(ledger,run):
        with ledger.connection() as db:
            l=link(db,run)
        if l is None or l["phase"] in ("new","denied"):
            return True
        if l["phase"]=="completed":
            _release(ledger,run,token,terminal="completed")
            return True
        if l["phase"]=="reserved":
            _release(ledger,run,token,terminal="never_submitted")
            mark(ledger,run,token,"fixture_stopped",allow_cancel=True,phase="stopped")
            return True
        if l["phase"] not in ("session_ready","submitted","stopped"):
            return False
        if l["phase"]=="stopped":
            return l["release_state"]=="released"
        a=_adapter(ledger,run,token)
        sid=l["session_id"]
        turn=a.reconcile(sid)["turn"]
        if turn is None:
            _release(ledger,run,token,terminal="never_submitted")
            mark(ledger,run,token,"fixture_stopped",allow_cancel=True,phase="stopped")
            return True
        if (turn["task"],turn["session"],turn["id"])!=(task_id(run),l["session_id"],l["turn_id"]):
            return False
        if turn["status"] in ACTIVE and turn["status"]!="outcome_unknown":
            _stop_exact_fixture(ledger,run,token,a,sid,turn)
            turn=a.reconcile(sid)["turn"]
        _replay(ledger,run,token,a,sid)
        if turn["status"] not in TERMINAL:
            return False
        _release(ledger,run,token,terminal=turn["status"])
        mark(ledger,run,token,"fixture_stopped",allow_cancel=True,phase="stopped",provider_state=turn["status"])
        return True
