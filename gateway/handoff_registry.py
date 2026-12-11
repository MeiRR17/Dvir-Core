"""Owner-local handoff draft registry. No execution, provider call or plan mutation."""
import json
import os
import pathlib
import sqlite3
import stat
import uuid
from contextlib import closing
from datetime import datetime, timezone

MAX_RECORDS=10000
HISTORY_LIMIT=100
MAX_CONTEXT_BYTES=65536
TRANSITIONS={"draft_registered":"delivery_reported","delivery_reported":"receipt_reported",
             "receipt_reported":"execution_reported","execution_reported":"results_reported",
             "results_reported":"evidence_review_recorded"}

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def checked_path(root):
    root=pathlib.Path(root)
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Registry root must be owner-only")
    path=root/"handoffs.sqlite"
    try:
        st=path.lstat()
    except FileNotFoundError:
        return path
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Registry file must be owner-only")
    return path

def register(root, context, current_contexts):
    """Only persist a server-derived, exactly matching current context."""
    raw=canonical(context)
    if len(raw.encode())>MAX_CONTEXT_BYTES or not isinstance(context,dict):
        raise ValueError("Invalid context")
    current=next((c for c in current_contexts if c.get("project")==context.get("project")),None)
    if current is None or canonical(current)!=raw:
        raise ValueError("Context no longer current")
    if (current.get("execution_authorized") is not False or
        current.get("requires_fresh_plan_and_permission_check") is not True or
        current.get("evidence_state")=="unavailable" or
        not all(current.get(k) for k in ("plan_id","plan_hash","step_id"))):
        raise ValueError("No eligible original step")
    path=checked_path(root)
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        os.close(fd)
    except FileExistsError:
        pass
    path=checked_path(root)
    record={"handoff_id":str(uuid.uuid4()),
            "registered_at_utc":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
            "state":"draft_registered","context":current,
            "execution_authorized":False,"delivery_verified":False}
    with closing(sqlite3.connect(path,timeout=3)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS handoffs (handoff_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        if db.execute("SELECT count(*) FROM handoffs").fetchone()[0]>=MAX_RECORDS:
            raise ValueError("Registry capacity reached")
        db.execute("INSERT INTO handoffs VALUES (?,?)",(record["handoff_id"],canonical(record)))
    return record

def lifecycle(db, handoff_id):
    """Replay a bounded append-only sequence. Older registries have no events."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='handoff_events'").fetchone():
        return []
    rows=db.execute("SELECT payload FROM handoff_events WHERE handoff_id=? ORDER BY rowid LIMIT 6",
                    (handoff_id,)).fetchall()
    events=[]
    state="draft_registered"
    for (raw,) in rows:
        if len(raw.encode())>32768:
            raise ValueError("Oversized lifecycle event")
        e=json.loads(raw)
        if (not isinstance(e,dict) or e.get("handoff_id")!=handoff_id or
            state not in TRANSITIONS or e.get("state")!=TRANSITIONS[state] or
            e.get("execution_authorized") is not False or e.get("attribution_verified") is not False):
            raise ValueError("Invalid lifecycle sequence")
        events.append(e)
        state=e["state"]
    return events

def evidence_review(context, snapshot):
    """Record the observed ledger state, not a proof of causation or test validity."""
    plan=next((p for p in snapshot["plans"] if p["project"]==context["project"]
               and p["id"]==context["plan_id"]),None)
    if not plan or plan["resume_metadata"]["plan_hash"]!=context["plan_hash"]:
        raise ValueError("Original plan unavailable or changed")
    step=next((s for s in plan["step_details"] if s["id"]==context["step_id"]),None)
    evidence=snapshot["evidence"]
    if not step or step["status"]!="done" or evidence["state"]!="available":
        raise ValueError("Completed step and available evidence required")
    rows=[e for e in evidence["records"] if e["link_state"]=="matched"
          and e["project"]==context["project"] and e["plan_id"]==context["plan_id"]
          and e["step_id"]==context["step_id"] and e["status"]=="verified"]
    if not rows:
        raise ValueError("No matching verified evidence record in current window")
    return {"ledger_step_status":"done","matching_verified_records":len(rows),
            "references":[{k:e[k] for k in ("run_id","evidence_id","commit_sha")} for e in rows[:10]],
            "coverage_limit":100,"references_truncated":len(rows)>10,
            "artifact_reverified":False,"acceptance_criteria_reverified":False}

def advance(root, handoff_id, expected_state, next_state, snapshot=None):
    """Explicit owner report, or a bounded server-observed evidence review."""
    if str(uuid.UUID(handoff_id))!=handoff_id or TRANSITIONS.get(expected_state)!=next_state or not next_state:
        raise ValueError("Invalid transition")
    path=checked_path(root)
    if not path.exists():
        raise ValueError("Registry unavailable")
    with closing(sqlite3.connect(path,timeout=3)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT payload FROM handoffs WHERE handoff_id=?",(handoff_id,)).fetchone()
        if not row:
            raise ValueError("Unknown handoff")
        draft=json.loads(row[0])
        if draft.get("handoff_id")!=handoff_id or draft.get("state")!="draft_registered":
            raise ValueError("Invalid draft")
        events=lifecycle(db,handoff_id)
        state=events[-1]["state"] if events else "draft_registered"
        if state!=expected_state:
            raise ValueError("Stale transition")
        review=evidence_review(draft["context"],snapshot) if next_state=="evidence_review_recorded" else None
        event={"handoff_id":handoff_id,"state":next_state,
               "recorded_at_utc":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
               "source":"local_ledger_observation" if review else "manual_owner_report",
               "execution_authorized":False,"attribution_verified":False,"evidence_review":review}
        db.execute("CREATE TABLE IF NOT EXISTS handoff_events (handoff_id TEXT NOT NULL, state TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(handoff_id,state))")
        db.execute("INSERT INTO handoff_events VALUES (?,?,?)",(handoff_id,next_state,canonical(event)))
    return event

def reconcile_result(root, report, evidence):
    """Read-only comparison of a model report with the exact stored plan and recent ledger."""
    import plans
    if not isinstance(report,dict) or set(report)!={"handoff_id","plan_hash","step_id","tests","files"}:
        raise ValueError("Invalid report fields")
    hid=report["handoff_id"]
    if not isinstance(hid,str) or str(uuid.UUID(hid))!=hid:
        raise ValueError("Invalid handoff identity")
    path=checked_path(root)
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        row=db.execute("SELECT payload FROM handoffs WHERE handoff_id=?",(hid,)).fetchone()
    if not row:
        raise ValueError("Unknown handoff")
    draft=json.loads(row[0])
    if draft.get("handoff_id")!=hid or draft.get("state")!="draft_registered":
        raise ValueError("Invalid draft")
    context=draft["context"]
    if report["plan_hash"]!=context["plan_hash"] or report["step_id"]!=context["step_id"]:
        raise ValueError("Report identity mismatch")
    pid=context["plan_id"]
    if str(uuid.UUID(pid))!=pid:
        raise ValueError("Invalid plan identity")
    plan=plans.read(pathlib.Path(root)/"plans"/(pid+".json"))
    if plan["project"]!=context["project"] or plan["plan_hash"]!=context["plan_hash"]:
        raise ValueError("Original plan identity mismatch")
    spec=next((s for s in plan["plan"]["steps"] if s["id"]==context["step_id"]),None)
    if spec is None:
        raise ValueError("Original step missing")
    required=spec["acceptance_tests"]
    expected=spec["expected_files"]
    def index_ok(i,total):
        return type(i) is int and 1<=i<=total
    reported={}
    if not isinstance(report["tests"],list) or len(report["tests"])>len(required):
        raise ValueError("Invalid test reports")
    for test in report["tests"]:
        if (not isinstance(test,dict) or set(test)!={"index","status"} or
            not index_ok(test["index"],len(required)) or test["index"] in reported or
            test["status"] not in ("passed","failed","not_run")):
            raise ValueError("Invalid test result")
        reported[test["index"]]=test["status"]
    files=report["files"]
    if (not isinstance(files,list) or len(files)>len(expected) or
        not all(index_ok(i,len(expected)) for i in files) or len(set(files))!=len(files)):
        raise ValueError("Invalid file report")
    available=evidence["state"]=="available"
    rows=[e for e in evidence["records"] if e["link_state"]=="matched"
          and e["project"]==context["project"] and e["plan_id"]==pid and e["step_id"]==spec["id"]
          and e["source"]=="controller"] if available else []
    tests=[]
    for i,criterion in enumerate(required,1):
        relevant=[e for e in rows if e["acceptance_criterion"]==criterion]
        verified=[e for e in relevant if e["status"]=="verified"]
        failed=[e for e in relevant if e["status"]=="failed"]
        claim=reported.get(i,"unreported")
        ledger=("unavailable" if not available else "mixed" if verified and failed else
                "verified_record" if verified else "failed_record" if failed else "no_decisive_record")
        comparison=("unreported" if claim=="unreported" else
                    "ledger_unavailable" if not available else "mixed_records" if ledger=="mixed" else
                    "consistent_record" if (claim,ledger) in (("passed","verified_record"),("failed","failed_record")) else
                    "contradictory_record" if (claim,ledger) in (("passed","failed_record"),("failed","verified_record")) else
                    "not_confirmed")
        tests.append({"index":i,"reported":claim,"ledger":ledger,"comparison":comparison,
                      "verified_records":len(verified),"failed_records":len(failed),
                      "references":[{k:e[k] for k in ("run_id","evidence_id","commit_sha")} for e in relevant[:3]],
                      "references_truncated":len(relevant)>3})
    return {"handoff_id":hid,"project":context["project"],"plan_id":pid,"step_id":spec["id"],
            "ledger_step_status":plan["steps"][spec["id"]]["status"],"tests":tests,
            "expected_file_count":len(expected),"reported_file_indices":sorted(files),
            "unreported_file_indices":[i for i in range(1,len(expected)+1) if i not in files],
            "registered_artifact_records":sum(e.get("artifact_registered") is True for e in rows) if available else None,
            "evidence_state":evidence["state"],"coverage_limit":100,
            "execution_authorized":False,"attribution_verified":False,
            "artifacts_reverified":False,"acceptance_criteria_reexecuted":False}

def history(root):
    """Read-only bounded history; missing storage never creates a database."""
    try:
        path=checked_path(root)
        if not path.exists():
            return {"state":"not_initialized","records":[],"truncated":False}
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            rows=db.execute("SELECT payload FROM handoffs ORDER BY rowid DESC LIMIT ?",(HISTORY_LIMIT+1,)).fetchall()
            histories={json.loads(raw)["handoff_id"]:lifecycle(db,json.loads(raw)["handoff_id"])
                       for (raw,) in rows[:HISTORY_LIMIT]}
        records=[]
        for (raw,) in rows[:HISTORY_LIMIT]:
            if len(raw.encode())>MAX_CONTEXT_BYTES+4096:
                raise ValueError("Oversized record")
            d=json.loads(raw)
            if (not isinstance(d,dict) or d.get("state")!="draft_registered" or
                d.get("execution_authorized") is not False or d.get("delivery_verified") is not False or
                str(uuid.UUID(d["handoff_id"]))!=d["handoff_id"] or not isinstance(d["context"],dict)):
                raise ValueError("Invalid registry record")
            records.append(d)
        return {"state":"available","records":records,"truncated":len(rows)>HISTORY_LIMIT,"lifecycles":histories}
    except FileNotFoundError:
        return {"state":"not_initialized","records":[],"truncated":False}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):
        return {"state":"unavailable","records":[],"truncated":False}
