"""Dagu adapter and fenced fixture worker. No network or provider invocation."""
import fcntl
import json
import os
import pathlib
import shlex
import signal
import stat
import subprocess
import sys
import time
import uuid
from .contract import canonical, digest, validate
from .ledger import Ledger, event, RUN_ID, TOKEN
from .library import qualified_fixture, fixture_goal_allowed

# Exit statuses are internal to this trusted worker, never parsed from agent text.
BLOCKED, TRANSIENT, FAILED = 69, 75, 1

def compile_dag(definition, root, run, token, python=None):
    order = validate(definition)
    if not qualified_fixture(definition):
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
        cmd = shlex.join([python,str(pathlib.Path(__file__).resolve().with_name("entry.py")),"step",str(root),run,token,id])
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
                "checks":["acceptance"],"fix_rounds":0 if review["passed"] else 1}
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
        d = json.loads(r["definition"])
        if digest(d) != r["definition_digest"] or not fixture_goal_allowed(d, r["goal"]):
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
    # Pure bounded action only. The DB commit below is the only side effect.
    try:
        if spec["action"] == "research.synthetic@1":
            # Registered synthetic-only action, no arbitrary command/path/input.
            # Import lazily so the existing P01 fixture has no research dependency.
            from integrations.research.workflow_action import execute
            output = execute(run_id=run, node_id=id, attempt=attempt,
                             definition_digest=digest(d),
                             timeout=min(spec["timeout_s"]-5, r["deadline"]-time.time()-5))
        else:
            output = fixture_action(spec["action"],goal,inputs,attempt)
        state = "succeeded" if output is not None else ("retry_pending" if attempt<spec["max_attempts"] else "failed")
    except (ValueError,PermissionError,KeyError,TypeError,OSError,RuntimeError,subprocess.SubprocessError,ImportError):
        output, state = None,"failed"
    with ledger.tx() as db:
        current = db.execute("SELECT token,state,deadline FROM runs WHERE id=?",(run,)).fetchone()
        if current is None or current["token"]!=token or current["state"] not in ("running","pause_requested","cancel_requested") or time.time() >= current["deadline"]:
            return BLOCKED
        # CAS protects against stale subprocesses even after dispatcher crash.
        cur=db.execute("UPDATE nodes SET state=?,output=?,output_digest=? WHERE run_id=? AND id=? AND attempts=? AND state='running'",
                       (state,canonical(output) if output is not None else None,digest(output) if output is not None else None,run,id,attempt))
        if cur.rowcount != 1:
            return BLOCKED
        event(db,run,"node_"+state,{"node_id":id,"attempt":attempt,"output_digest":digest(output) if output is not None else None})
    return 0 if state=="succeeded" else TRANSIENT if state=="retry_pending" else FAILED

def _stop_owned(p):
    if p.poll() is not None:
        return
    try:
        os.killpg(p.pid,signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait(timeout=5)

class Dispatcher:
    def __init__(self,ledger,dagu="/opt/homebrew/bin/dagu"):
        self.ledger=ledger
        self.dagu=str(pathlib.Path(dagu).resolve())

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
                if digest(definition)!=r["definition_digest"] or not fixture_goal_allowed(definition, r["goal"]):
                    db.execute("UPDATE runs SET state='failed',reason='definition not qualified' WHERE id=?",(run,))
                    event(db,run,"failed",{"reason":"definition not qualified"})
                    return run
                token=uuid.uuid4().hex
                engine_ref=uuid.uuid4().hex
                db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(token,engine_ref,run))
                event(db,run,"leased",{"engine_run_ref":engine_ref,"worker":"local-fixture"})
            code, reason = None, None
            p=None
            try:
                work=self.ledger.root/"engine"/engine_ref
                work.mkdir(mode=0o700,parents=True,exist_ok=False)
                home=work/"home"
                home.mkdir(mode=0o700)
                dag=work/"workflow.yaml"
                dag.write_text(compile_dag(definition,self.ledger.root,run,token),encoding="utf-8")
                env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(home),
                     "DAGU_HOME":str(home),"TMPDIR":str(work),
                     "PYTHONPATH":str(pathlib.Path(__file__).resolve().parents[1]),
                     "PYTHONDONTWRITEBYTECODE":"1"}
                with (work/"dagu.log").open("xb") as log:
                    p=subprocess.Popen([self.dagu,"start","--dagu-home",str(home),"--run-id",engine_ref,str(dag)],
                        cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                    while p.poll() is None:
                        with self.ledger.connection() as db:
                            state=db.execute("SELECT state FROM runs WHERE id=?",(run,)).fetchone()[0]
                        if state=="cancel_requested" or time.time()>=r["deadline"]:
                            reason="cancel requested" if state=="cancel_requested" else "deadline expired"
                            _stop_owned(p)
                            break
                        # Pause is cooperative: next node is blocked; current pure node can checkpoint.
                        time.sleep(.05)
                    code=p.wait()
            except (OSError,ValueError,subprocess.SubprocessError):
                reason="engine launch or control failed"
                if p is not None:
                    try:
                        _stop_owned(p)
                    except subprocess.SubprocessError:
                        reason="engine termination unconfirmed"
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
                if reason=="engine termination unconfirmed":
                    target="outcome_unknown"
                elif current["state"]=="cancel_requested":
                    target="canceled"
                elif current["state"]=="pause_requested" and not unfinished:
                    target="paused"
                elif code==0 and all_verified and final_valid and time.time()<r["deadline"]:
                    target="succeeded"
                elif unfinished:
                    target="outcome_unknown"
                else:
                    target="failed"
                if target=="failed" and reason is None:
                    reason="engine failed or completion evidence missing"
                db.execute("UPDATE runs SET state=?,token=NULL,reason=? WHERE id=?",(target,reason,run))
                event(db,run,target,{"engine_exit":code,"reason":reason,"verified":target=="succeeded"})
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
