"""Dagu adapter and fenced fixture worker. No network or provider invocation."""
import fcntl
import json
import os
import pathlib
import shlex
import signal
import stat
import sqlite3
import subprocess
import sys
import time
import uuid
from .contract import canonical, digest, validate
from .ledger import Ledger, event, RUN_ID, TOKEN, guarded, policy_denial, deny_pending
from .library import fixture

# Exit statuses are internal to this trusted worker, never parsed from agent text.
BLOCKED, TRANSIENT, FAILED = 69, 75, 1

def compile_dag(definition, root, run, token, python=None, import_root=None):
    order = validate(definition)
    if digest(definition) != digest(fixture()):
        raise PermissionError("no qualified action mapping for template")
    if not RUN_ID.fullmatch(run) or not TOKEN.fullmatch(token):
        raise ValueError("invalid engine identity")
    python = python or sys.executable
    # Only fixed executable, module, internal state path and validated identifiers.
    # Goal and all user text remain in the private DB, never in a shell command.
    by_id = {n["id"]: n for n in definition["nodes"]}
    lines = ["type: graph", "max_active_steps: 1",
             "timeout_sec: "+str(definition["limits"]["timeout_s"]), "steps:"]
    for id in order:
        n = by_id[id]
        entry=[python,str(pathlib.Path(__file__).resolve().with_name("entry.py"))]
        if import_root is not None:
            # Dagu sanitizes PYTHONPATH; make the exact read-only projected
            # product import root explicit without exposing the real checkout.
            from workspaces.execution_containment import protected_step_bootstrap
            entry=[python,"-c",protected_step_bootstrap(import_root)]
        cmd=shlex.join([*entry,"step",str(root),run,token,id])
        lines.extend(["  - name: "+id, "    command: "+json.dumps(cmd),
                      "    timeout_sec: "+str(n["timeout_s"])])
        if n["depends_on"]:
            lines.append("    depends:")
            lines.extend("      - "+dep for dep in n["depends_on"])
        if n["max_attempts"] > 1:
            lines.extend(["    retry_policy:","      limit: "+str(n["max_attempts"]-1),
                          "      interval_sec: 1"])
    return "\n".join(lines)+"\n"

def fixture_action(action, goal, inputs, attempt):
    if action == "fixture.plan@1":
        return {"goal":goal,"steps":["produce draft","review acceptance criteria","repair once","verify"]}
    if action == "fixture.execute@1":
        if attempt == 1:
            return None  # known transient failure, no effect
        return {"goal":inputs["plan"]["goal"],"checks":[],"content":"Synthetic draft"}
    if action == "fixture.review@1":
        draft = inputs["execute"]
        return {"passed":draft["goal"]==goal and "acceptance" in draft["checks"],
                "findings":["missing acceptance evidence"] if "acceptance" not in draft["checks"] else [],
                "draft":draft}
    if action == "fixture.fix@1":
        review = inputs["review"]
        draft = review["draft"]
        return {"goal":draft["goal"],"content":draft["content"],
                "checks":["acceptance"],"fix_rounds":0 if review["passed"] else 1,
                **({"task_id":draft["task_id"]} if "task_id" in draft else {})}
    if action == "fixture.verify@1":
        draft = inputs["fix"]
        if draft["goal"]!=goal or draft["checks"]!=["acceptance"] or draft["fix_rounds"]>1:
            raise ValueError("verification failed")
        return {"verified":True,"artifact":draft}
    if action == "fixture.deliver@1":
        checked = inputs["verify"]
        if checked["verified"] is not True:
            raise ValueError("no evidence")
        return {"artifact":checked["artifact"],"sha256":digest(checked["artifact"])}
    raise PermissionError("unqualified action")

def execute_step(ledger, run, token, id):
    with ledger.tx() as db:
        r = db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
        if r is None or r["token"] != token or r["state"] != "running" or time.time() >= r["deadline"]:
            return BLOCKED
        if policy_denial(db,run):
            return BLOCKED
        d = json.loads(r["definition"])
        integrated=db.execute("SELECT 1 FROM integration_links WHERE run_id=?",(run,)).fetchone() is not None
        request=digest({"definition":d,"goal":r["goal"],**({"mode":"integrated-fixture"} if integrated else {})})
        if digest(d) != r["definition_digest"] or digest(d) != digest(fixture()) or request!=r["request_digest"]:
            return BLOCKED
        if integrated:
            from .integrated_fixture import assert_canonical
            try:
                assert_canonical(ledger,db,run,token)
            except (PermissionError,RuntimeError,sqlite3.Error):
                return BLOCKED
        spec = next((n for n in d["nodes"] if n["id"]==id),None)
        if spec is None:
            return BLOCKED
        n = db.execute("SELECT * FROM nodes WHERE run_id=? AND id=?",(run,id)).fetchone()
        if n["state"]=="succeeded":
            if digest(json.loads(n["output"])) != n["output_digest"]:
                return FAILED
            return 0
        if n["state"] not in ("queued","retry_pending") or n["attempts"] >= spec["max_attempts"]:
            return BLOCKED
        inputs = {}
        for dep in spec["depends_on"]:
            p = db.execute("SELECT * FROM nodes WHERE run_id=? AND id=?",(run,dep)).fetchone()
            if p is None or p["state"]!="succeeded":
                return BLOCKED
            val = json.loads(p["output"])
            if digest(val)!=p["output_digest"]:
                return FAILED
            inputs[dep]=val
        attempt = n["attempts"]+1
        db.execute("UPDATE nodes SET state='running',attempts=? WHERE run_id=? AND id=?",(attempt,run,id))
        event(db,run,"node_started",{"node_id":id,"attempt":attempt,"idempotency_key":digest([run,id])})
        goal = r["goal"]
    # Only the registered local fixture may call peer adapters. All effects are private local receipts.
    try:
        if integrated and id=="execute" and attempt>1:
            from .integrated_fixture import execute
            output=execute(ledger,run,token,goal)
        else:
            output = fixture_action(spec["action"],goal,inputs,attempt)
        state = "succeeded" if output is not None else ("retry_pending" if attempt<spec["max_attempts"] else "failed")
    except (ValueError,PermissionError,KeyError,TypeError):
        output, state = None,"failed"
    except RuntimeError:
        if not integrated:
            raise
        # Leave the checkpoint uncommitted; only reconciled fixture work can replay.
        return BLOCKED
    except (OSError,sqlite3.Error):
        if not integrated:
            raise
        return BLOCKED
    with ledger.tx() as db:
        current = db.execute("SELECT token,state,deadline FROM runs WHERE id=?",(run,)).fetchone()
        if current is None or current["token"]!=token or current["state"] not in ("running","pause_requested","cancel_requested") or time.time() >= current["deadline"]:
            return BLOCKED
        if policy_denial(db,run):
            return BLOCKED
        if integrated:
            from .integrated_fixture import assert_canonical
            try:
                assert_canonical(ledger,db,run,token)
            except (PermissionError,RuntimeError,sqlite3.Error):
                return BLOCKED
        # CAS protects against stale subprocesses even after dispatcher crash.
        cur=db.execute("UPDATE nodes SET state=?,output=?,output_digest=? WHERE run_id=? AND id=? AND attempts=? AND state='running'",
                       (state,canonical(output) if output is not None else None,digest(output) if output is not None else None,run,id,attempt))
        if cur.rowcount != 1:
            return BLOCKED
        event(db,run,"node_"+state,{"node_id":id,"attempt":attempt,"output_digest":digest(output) if output is not None else None})
    return 0 if state=="succeeded" else TRANSIENT if state=="retry_pending" else FAILED

class Dispatcher:
    def __init__(self,ledger,dagu="/opt/homebrew/bin/dagu"):
        self.ledger=ledger
        self.dagu=str(pathlib.Path(dagu).resolve())

    def _recover_cancellation(self):
        # Only invoked while the dispatcher lock is exclusively held.
        # Fence the old worker first, then observe/cancel its known task.
        with self.ledger.tx() as db:
            candidates=db.execute("""SELECT r.id,r.state,i.resource_contract,i.release_state FROM runs r JOIN integration_links i ON i.run_id=r.id
                WHERE r.state='cancel_requested' AND (i.phase NOT IN ('new','denied','stopped') OR r.token IS NOT NULL)""").fetchall()
        for row in candidates:
            run=row["id"]
            with self.ledger.tx() as db:
                db.execute("UPDATE nodes SET state='outcome_unknown' WHERE run_id=? AND state='running'",(run,))
                db.execute("UPDATE integration_links SET phase='unknown' WHERE run_id=?",(run,))
                db.execute("UPDATE runs SET state='outcome_unknown',reason='old engine stop unverified' WHERE id=?",(run,))
                event(db,run,"outcome_unknown",{"reason":"restart requires independent quiescence"})

    def run_next(self):
        lockpath=self.ledger.root/"dispatcher.lock"
        fd=os.open(lockpath,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"a") as lock:
            st=os.fstat(lock.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise PermissionError("invalid dispatcher lock")
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                return None
            with self.ledger.tx() as db:
                deny_pending(db)
            self._recover_cancellation()
            with self.ledger.tx() as db:
                deny_pending(db)
                self.ledger.reconcile(db)
                # Expired queued tasks do not execute.
                expired=db.execute("SELECT id FROM runs WHERE state='queued' AND deadline<=?",(time.time(),)).fetchall()
                for row in expired:
                    db.execute("UPDATE runs SET state='failed',reason='deadline expired' WHERE id=?",(row["id"],))
                    event(db,row["id"],"failed",{"reason":"deadline expired"})
                r=db.execute("SELECT * FROM runs WHERE state='queued' ORDER BY created,id LIMIT 1").fetchone()
                if r is None:
                    return None
                run=r["id"]
                definition=json.loads(r["definition"])
                if policy_denial(db,run):
                    db.execute("UPDATE runs SET state='failed',reason='dispatch denied' WHERE id=?",(run,))
                    event(db,run,"failed",{"reason":"dispatch denied"})
                    return run
                integrated=db.execute("SELECT 1 FROM integration_links WHERE run_id=?",(run,)).fetchone() is not None
                request=digest({"definition":definition,"goal":r["goal"],**({"mode":"integrated-fixture"} if integrated else {})})
                if digest(definition)!=r["definition_digest"] or digest(definition)!=digest(fixture()) or request!=r["request_digest"]:
                    db.execute("UPDATE runs SET state='failed',reason='definition not qualified' WHERE id=?",(run,))
                    event(db,run,"failed",{"reason":"definition not qualified"})
                    return run
                token=uuid.uuid4().hex
                engine_ref=uuid.uuid4().hex
                integrated=db.execute("SELECT 1 FROM integration_links WHERE run_id=?",(run,)).fetchone() is not None
                pilot=guarded(db)
                from .integrated_fixture import reserve_canonical
                from dashboard.resource_admission import ResourceBusy
                db.execute("SAVEPOINT canonical_admission")
                try:
                    # Tentative fence/event and reservation are one savepoint.
                    # Resource contention must not consume a queued run.
                    db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(token,engine_ref,run))
                    event(db,run,"leased",{"engine_run_ref":engine_ref,"worker":"local-fixture"})
                    reserve_canonical(self.ledger,db,run,token,engine_ref)
                    launch_binding=dict(db.execute("SELECT * FROM resource_run_bindings WHERE run=?",(run,)).fetchone())
                    db.execute("RELEASE canonical_admission")
                except ResourceBusy:
                    db.execute("ROLLBACK TO canonical_admission")
                    db.execute("RELEASE canonical_admission")
                    return None
                except (PermissionError,ImportError,sqlite3.Error):
                    db.execute("ROLLBACK TO canonical_admission")
                    db.execute("RELEASE canonical_admission")
                    db.execute("UPDATE runs SET state='failed',token=NULL,reason='canonical resource denied' WHERE id=?",(run,))
                    event(db,run,"failed",{"reason":"canonical resource denied"})
                    return run
            code, reason = None, None
            p=None
            group=None
            domain=None
            terminal_verify=None
            launch_attempted=False
            try:
                from .integrated_fixture import prepare
                prepare(self.ledger,run,token)
                work=self.ledger.root/"engine"/engine_ref
                work.mkdir(mode=0o700,parents=True,exist_ok=False)
                home=work/"home"
                home.mkdir(mode=0o700)
                dag=work/"workflow.yaml"
                from workspaces.execution_containment import prepare_import_root
                import_root=prepare_import_root(work)
                dag.write_text(compile_dag(definition,self.ledger.root,run,token,
                    python=str(pathlib.Path(sys.executable).resolve(strict=True)),import_root=import_root),encoding="utf-8")
                env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(home),
                     "DAGU_HOME":str(home),"TMPDIR":str(work),
                     "PYTHONPATH":str(pathlib.Path(__file__).resolve().parents[1]),
                     "PYTHONDONTWRITEBYTECODE":"1"}
                with (work/"dagu.log").open("xb") as log:
                    # Serialize the final grant check with Popen against revocation.
                    with self.ledger.tx() as db:
                        denied=policy_denial(db,run)
                        state=db.execute("SELECT state,token FROM runs WHERE id=?",(run,)).fetchone()
                        if denied or state["state"]!="running" or state["token"]!=token or time.time()>=r["deadline"]:
                            raise PermissionError(denied or "launch authority lost")
                        from .integrated_fixture import assert_canonical
                        assert_canonical(self.ledger,db,run,token)
                        from workspaces.execution_containment import engine_command, FixtureDomain, gated_engine_command
                        from workspaces.owned_process_tree import OwnedProcessGroup, TerminalVerifier
                        command,sandbox_env=engine_command(
                            [self.dagu,"start","--dagu-home",str(home),"--run-id",engine_ref,str(dag)],
                            self.ledger.root,work,env)
                        domain=FixtureDomain(self.ledger.root,work)
                        launch_attempted=True
                        p=subprocess.Popen(gated_engine_command(command),cwd=work,env=sandbox_env,stdin=subprocess.PIPE,
                            stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                        group=OwnedProcessGroup(p)
                        terminal_verify=TerminalVerifier(launch_binding,group,domain.quiescent)
                    # The sandboxed child blocks on a trusted gate. Observe
                    # the actual kernel profile before permitting engine exec.
                    end=time.monotonic()+5
                    while not domain.observe_group(p.pid):
                        if group.leader_exited() or time.monotonic()>=end:
                            raise RuntimeError("sandbox membership unverified")
                        time.sleep(.025)
                    with self.ledger.tx() as db:
                        assert_canonical(self.ledger,db,run,token)
                        if policy_denial(db,run):
                            raise PermissionError("engine authority revoked")
                        event(db,run,"fixture_domain_observed",{"engine_ref":engine_ref,"task_id":launch_binding["task"]})
                        p.stdin.write(b"G")
                        p.stdin.close()
                    while not group.leader_exited():
                        with self.ledger.connection() as db:
                            state=db.execute("SELECT state FROM runs WHERE id=?",(run,)).fetchone()[0]
                            denied=policy_denial(db,run)
                        if denied or state=="cancel_requested" or time.time()>=r["deadline"]:
                            reason=denied or ("cancel requested" if state=="cancel_requested" else "deadline expired")
                            break
                        # Pause is cooperative: next node is blocked; current pure node can checkpoint.
                        time.sleep(.05)
                    code=group.stop().returncode
            except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError):
                reason="engine launch or control failed"
                if p is not None and p.stdin is not None and not p.stdin.closed:
                    p.stdin.close()
                if group is not None:
                    try:
                        code=group.stop().returncode
                    except (RuntimeError,OSError,subprocess.SubprocessError):
                        reason="engine termination unconfirmed"
            owned_engine_exited=(not launch_attempted or (group is not None and group.group_exit is not None)) and reason!="engine termination unconfirmed"
            if not launch_attempted:
                # An exact locally observed denial before any engine Popen.
                # Not a substitute for a live process terminal proof.
                terminal_verify=lambda b: all(b[k]==launch_binding[k] for k in ("run","fence","engine","task","lease","worker","provider"))

            if not owned_engine_exited:
                reason="engine termination unconfirmed"
            settled=owned_engine_exited
            if integrated:
                with self.ledger.connection() as db:
                    rstate=db.execute("SELECT state FROM runs WHERE id=?",(run,)).fetchone()[0]
                    phase=db.execute("SELECT phase FROM integration_links WHERE run_id=?",(run,)).fetchone()[0]
                # A guarded run retains its reservation through actual engine exit.
                if pilot and phase=="completed" and reason!="engine termination unconfirmed":
                    from .integrated_fixture import release_completed
                    try:
                        release_completed(self.ledger,run,token)
                    except (RuntimeError,ValueError,PermissionError,OSError,sqlite3.Error):
                        settled=False
                if (rstate=="cancel_requested" or reason is not None or (code!=0 and rstate!="pause_requested")) and phase not in ("new","denied","completed"):
                    from .integrated_fixture import settle
                    try:
                        settled=settle(self.ledger,run,token) and owned_engine_exited
                    except (RuntimeError,ValueError,PermissionError,OSError,sqlite3.Error):
                        settled=False
            with self.ledger.tx() as db:
                current=db.execute("SELECT state,token FROM runs WHERE id=?",(run,)).fetchone()
                if current["token"]!=token:
                    return run
                rows=db.execute("SELECT * FROM nodes WHERE run_id=?",(run,)).fetchall()
                unfinished=[n for n in rows if n["state"]=="running"]
                if unfinished:
                    db.execute("UPDATE nodes SET state='outcome_unknown' WHERE run_id=? AND state='running'",(run,))
                all_verified=(len(rows)==len(definition["nodes"]) and all(n["state"]=="succeeded" and n["output"] is not None and digest(json.loads(n["output"]))==n["output_digest"] for n in rows))
                final=next(n for n in rows if n["id"]==definition["output"])
                final_valid=False
                if all_verified:
                    receipt=json.loads(final["output"])
                    final_valid=isinstance(receipt,dict) and "artifact" in receipt and receipt.get("sha256")==digest(receipt["artifact"])
                # Cancellation only confirmed for fixture domain, after process exit and fencing.
                canonical_resource=False
                if integrated:
                    il=db.execute("SELECT phase,release_state,resource_contract FROM integration_links WHERE run_id=?",(run,)).fetchone()
                    canonical_resource=il["resource_contract"]=="a6-canonical-v1"
                    if not settled:
                        db.execute("UPDATE integration_links SET phase='unknown' WHERE run_id=?",(run,))
                    if all_verified:
                        full=db.execute("SELECT task_id,result_digest FROM integration_links WHERE run_id=?",(run,)).fetchone()
                        if (il["phase"]!="completed" or il["release_state"]!=("reserved" if canonical_resource else "released")
                            or not final_valid or receipt["artifact"].get("task_id")!=full["task_id"]
                            or digest(receipt["artifact"].get("content"))!=full["result_digest"]):
                            final_valid=False
                if reason=="engine termination unconfirmed" or not settled:
                    target="outcome_unknown"
                elif policy_denial(db,run):
                    target="failed"
                    reason=policy_denial(db,run)
                elif current["state"]=="cancel_requested":
                    target="canceled"
                elif current["state"]=="pause_requested" and not unfinished:
                    target="paused"
                elif code==0 and all_verified and final_valid and time.time()<r["deadline"]:
                    target="succeeded"
                elif unfinished and (not integrated or phase not in ("stopped","denied")):
                    target="outcome_unknown"
                else:
                    target="failed"
                if target=="failed" and reason is None:
                    reason="engine failed or completion evidence missing"
                if canonical_resource:
                    # A6 settles the exact lease with terminal state in the
                    # same transaction. Unknown outcomes retain the fence.
                    if target in ("succeeded","failed","canceled","paused"):
                        from .integrated_fixture import settle_canonical
                        db.execute("UPDATE runs SET state=?,reason=? WHERE id=?",(target,reason,run))
                        try:
                            released=settle_canonical(self.ledger,db,run,token,engine_ref,
                                terminal_verify=terminal_verify)
                        except (PermissionError,RuntimeError,sqlite3.Error):
                            released=False
                        if not released:
                            target="outcome_unknown"
                            reason="canonical settlement unconfirmed"
                            db.execute("UPDATE integration_links SET phase='unknown' WHERE run_id=?",(run,))
                    if target=="outcome_unknown":
                        db.execute("UPDATE runs SET state=?,reason=? WHERE id=?",(target,reason,run))
                    else:
                        db.execute("UPDATE runs SET state=?,token=NULL,reason=? WHERE id=?",(target,reason,run))
                else:
                    db.execute("UPDATE runs SET state=?,token=NULL,reason=? WHERE id=?",(target,reason,run))
                event(db,run,target,{"engine_exit":code,"reason":reason,"verified":target=="succeeded"})
            if domain is not None:
                domain.close()
            return run


def drain(dispatcher, max_runs=8):
    if type(max_runs) is not int or not 1<=max_runs<=32:
        raise ValueError("invalid bounded batch")
    processed=[]
    for _ in range(max_runs):
        run=dispatcher.run_next()
        if run is None:
            break
        processed.append(run)
    return processed
