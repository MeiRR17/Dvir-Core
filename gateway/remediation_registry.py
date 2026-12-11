"""Owner-local remediation baselines and conservative reassessment; never execute work."""
import json
import os
import pathlib
import sqlite3
import stat
from contextlib import closing
from datetime import datetime,timezone
from remediation import build_remediation,canonical
import plans

LIMIT=1000
HISTORY=30

def db_path(root):
    root=pathlib.Path(root)
    info=root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError("Private root required")
    path=root/"remediation.sqlite"
    try:
        info=path.lstat()
    except FileNotFoundError:
        return path
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError("Private registry required")
    return path

def register(root, snapshot, project, offset, fingerprint, plan_hash):
    draft=build_remediation(snapshot["quality_gates"],project,offset)
    if draft["finding_fingerprint"]!=fingerprint or draft["plan_hash"]!=plan_hash:
        raise ValueError("Stale preview")
    plans={p["id"]:p for p in snapshot["plans"] if p["project"]==project}
    sources=draft["source_findings"]
    identities={pid:plans[pid]["resume_metadata"]["plan_hash"] for pid in
                {f["plan_id"] for f in sources if f["plan_id"] is not None}}
    record={"project":project,"offset":offset,"finding_fingerprint":fingerprint,
            "plan_hash":plan_hash,"source_findings":sources,"original_plan_hashes":identities,
            "registered_at_utc":datetime.now(timezone.utc).isoformat(),
            "execution_authorized":False,"delivery_authorized":False}
    path=db_path(root)
    try:
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(fd)
    except FileExistsError:
        pass
    path=db_path(root)
    with closing(sqlite3.connect(path,timeout=3)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS baselines (id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL, offset INTEGER NOT NULL, payload TEXT NOT NULL, UNIQUE(fingerprint,offset))")
        old=db.execute("SELECT id,payload FROM baselines WHERE fingerprint=? AND offset=?",(fingerprint,offset)).fetchone()
        if old:
            previous=json.loads(old[1])
            if previous["original_plan_hashes"]!=identities or previous["plan_hash"]!=plan_hash:
                raise ValueError("Original plan identity changed")
            return dict(previous,baseline_id=old[0])
        if db.execute("SELECT count(*) FROM baselines").fetchone()[0]>=LIMIT:
            raise ValueError("Registry capacity reached")
        cursor=db.execute("INSERT INTO baselines(fingerprint,offset,payload) VALUES (?,?,?)",(fingerprint,offset,canonical(record)))
        return dict(record,baseline_id=cursor.lastrowid)

def reassess(record,snapshot):
    project=record["project"]
    current=next((p for p in snapshot["quality_gates"]["projects"] if p["project"]==project),None)
    plans={p["id"]:p for p in snapshot["plans"] if p["project"]==project}
    evidence_available=snapshot["evidence"]["state"]=="available"
    def key(f):return (f["code"],f["plan_id"],f["step_id"])
    indexed={key(f):f for f in current["findings"]} if current else {}
    rows=[]
    for f in record["source_findings"]:
        pid,sid=f["plan_id"],f["step_id"]
        now=indexed.get(key(f))
        plan=plans.get(pid)
        if not current or (pid is not None and (not plan or
            plan["resume_metadata"]["plan_hash"]!=record["original_plan_hashes"].get(pid) or
            (sid is not None and not any(s["id"]==sid for s in plan["step_details"])))):
            state="scope_unavailable_or_changed"
        elif now:
            state="still_observed" if now["count"]==f["count"] else "count_changed"
        elif not evidence_available:
            state="coverage_unavailable"
        else:
            state="not_observed_in_current_window"
        rows.append({"remediation_step_id":f["remediation_step_id"],"code":f["code"],
                     "plan_id":pid,"step_id":sid,"state":state,
                     "original_count":f["count"],"current_count":now["count"] if now else None,
                     "resolution_verified":False})
    return {"rows":rows,"execution_authorized":False,"delivery_authorized":False,
            "resolution_verified":False,"coverage_limit":100}

def load_baseline(root, baseline_id):
    if type(baseline_id) is not int or baseline_id<=0:
        raise ValueError("Invalid baseline ID")
    path=db_path(root)
    with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        row=db.execute("SELECT payload FROM baselines WHERE id=?",(baseline_id,)).fetchone()
    if not row or len(row[0].encode())>65536:
        raise ValueError("Baseline unavailable")
    record=json.loads(row[0])
    if record["execution_authorized"] is not False or record["delivery_authorized"] is not False:
        raise ValueError("Invalid baseline")
    return record

def execution_link(root,record):
    pid=plans.remediation_draft_id(record["project"],record["finding_fingerprint"],record["offset"])
    path=pathlib.Path(root)/"plans"/(pid+".json")
    try:
        d=plans.read(path)
    except FileNotFoundError:
        return {"state":"not_registered","plan_id":pid,"execution_authorized":False}
    except (ValueError,OSError,TypeError,KeyError,AttributeError):
        return {"state":"unavailable","plan_id":pid,"execution_authorized":False}
    if (d["project"]!=record["project"] or d["plan_hash"]!=record["plan_hash"] or
        d.get("remediation_origin")!={"finding_fingerprint":record["finding_fingerprint"],"offset":record["offset"]}):
        return {"state":"identity_mismatch","plan_id":pid,"execution_authorized":False}
    return {"state":"linked","plan_id":pid,"plan_status":d["status"],
            "steps":[{"remediation_step_id":s["id"],"status":d["steps"][s["id"]]["status"]}
                     for s in d["plan"]["steps"]],"execution_authorized":False}

def create_execution_draft(root,snapshot,baseline_id):
    record=load_baseline(root,baseline_id)
    if record["offset"]!=0:
        raise ValueError("Later batches require separate coordination")
    link=execution_link(root,record)
    if link["state"]=="linked":return link
    if link["state"]!="not_registered":raise ValueError("Existing plan unavailable")
    draft=build_remediation(snapshot["quality_gates"],record["project"],record["offset"])
    if (draft["finding_fingerprint"]!=record["finding_fingerprint"] or draft["plan_hash"]!=record["plan_hash"]):
        raise ValueError("Stale baseline")
    visible={p["id"]:p["resume_metadata"]["plan_hash"] for p in snapshot["plans"]
             if p["project"]==record["project"]}
    if any(visible.get(pid)!=digest for pid,digest in record["original_plan_hashes"].items()):
        raise ValueError("Original plan identity changed")
    if pathlib.Path(root)!=pathlib.Path(plans.r.ROOT):
        raise ValueError("Registry root mismatch")
    plans.plan_create_remediation_draft(draft["plan"],record["project"],
                                       record["finding_fingerprint"],record["offset"])
    return execution_link(root,record)

def history(root,snapshot):
    try:
        path=db_path(root)
        if not path.exists():return {"state":"not_initialized","records":[]}
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            rows=db.execute("SELECT id,payload FROM baselines ORDER BY id DESC LIMIT ?",(HISTORY+1,)).fetchall()
        records=[]
        for bid,raw in rows[:HISTORY]:
            if len(raw.encode())>65536:raise ValueError("Oversized baseline")
            record=json.loads(raw)
            if record["execution_authorized"] is not False or record["delivery_authorized"] is not False:
                raise ValueError("Invalid baseline")
            records.append(dict(record,baseline_id=bid,reassessment=reassess(record,snapshot),execution_link=execution_link(root,record)))
        return {"state":"available","records":records,"truncated":len(rows)>HISTORY}
    except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error):
        return {"state":"unavailable","records":[]}
