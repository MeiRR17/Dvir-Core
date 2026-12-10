"""A08: private artifact verification and read-only results projection.

Local trusted controller boundary, not an authenticated IPC endpoint. A hash
proves file integrity against a manifest, not truth of a test claim. The
trusted test adapter must attest manifest provenance before completion.
No automatic publishing, deletion, screenshot capture or external effects.
"""
import os
import stat
import re
import json
import hashlib
import datetime
from contextlib import contextmanager
from pathlib import Path
import registry
import bindings
import plans
import broker
import scheduler

MAX_MANIFEST=256*1024
MAX_ARTIFACT=64*1024*1024
MAX_RUNS=2000
KINDS={"test_evidence","screenshot","rendered_preview","artifact","reference","mockup"}
SAFE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\Z")

def _name(v):
    if not isinstance(v,str) or not SAFE.fullmatch(v) or v in (".",".."):
        raise ValueError("invalid path component")
    return v

def _project(v):
    return v if v=="dvir-workspaces" else bindings._project(v)

@contextmanager
def _dir(root,parts=()):
    """Open directories relative to held descriptors; never follow symlinks."""
    root=Path(root)
    if not root.is_absolute() or ".." in root.parts:raise ValueError("absolute private root required")
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open("/",flags)
    try:
        for name in root.parts[1:]:
            nxt=os.open(name,flags,dir_fd=fd);os.close(fd);fd=nxt
        def private():
            s=os.fstat(fd)
            if s.st_uid!=os.getuid() or s.st_mode&0o077:raise ValueError("nonprivate evidence directory")
        private()
        for name in parts:
            nxt=os.open(_name(name),flags,dir_fd=fd);os.close(fd);fd=nxt;private()
        yield fd
    finally:os.close(fd)

def _read(fd,name,limit,*,data=False):
    n=_name(name)
    f=os.open(n,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    try:
        s=os.fstat(f)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1:
            raise ValueError("unsafe artifact")
        if s.st_size>limit:raise ValueError("artifact too large")
        h=hashlib.sha256();chunks=[];size=0
        while True:
            b=os.read(f,65536)
            if not b:break
            size+=len(b)
            if size>limit:raise ValueError("artifact grew beyond limit")
            h.update(b)
            if data:chunks.append(b)
        end=os.fstat(f)
        if (s.st_size,s.st_mtime_ns,s.st_ctime_ns)!=(end.st_size,end.st_mtime_ns,end.st_ctime_ns) or size!=s.st_size:
            raise ValueError("artifact changed during read")
        return h.hexdigest(),size,b"".join(chunks) if data else None
    finally:os.close(f)

def _json(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate key")
            d[k]=v
        return d
    return json.loads(raw,object_pairs_hook=unique)

def inspect(root,project,task,run):
    """Read one immutable run location. Only integrity-verified items get preview status."""
    _project(project);plans._task_id(task);bindings._project(run)
    with _dir(root,(project,task,run)) as fd:
        digest,_,raw=_read(fd,"manifest.json",MAX_MANIFEST,data=True)
        doc=_json(raw)
        if not isinstance(doc,dict) or type(doc.get("schema_version")) is not int or doc["schema_version"] not in (1,2):
            raise ValueError("unsupported manifest")
        if (doc.get("project"),doc.get("task"),doc.get("run_id"))!=(project,task,run):
            raise ValueError("manifest identity mismatch")
        created=datetime.datetime.fromisoformat(doc["created_at"])
        if created.tzinfo is None:raise ValueError("timestamp must have timezone")
        kind=registry._text(doc.get("evidence_class"),128)
        items=doc.get("items")
        if not isinstance(items,list) or not 1<=len(items)<=100:raise ValueError("invalid artifact list")
        seen=set();rows=[]
        for item in items:
            if not isinstance(item,dict):raise ValueError("invalid artifact record")
            name=_name(item.get("file"));expected=plans._digest(item.get("sha256"));size=item.get("size");category=item.get("kind")
            if name=="manifest.json" or name in seen or category not in KINDS or type(size) is not int or not 0<=size<=MAX_ARTIFACT:
                raise ValueError("invalid artifact metadata")
            seen.add(name)
            try:
                actual,length,_=_read(fd,name,MAX_ARTIFACT)
                status="verified" if (actual,length)==(expected,size) else "changed"
            except FileNotFoundError:status="missing"
            except (OSError,ValueError):status="unsafe"
            rows.append({"file":name,"sha256":expected,"size":size,"kind":category,"status":status,
                         "preview_allowed":status=="verified" and category in {"screenshot","rendered_preview","artifact","reference","mockup"}})
        return {"project":project,"task":task,"run_id":run,"manifest_digest":digest,
                "created_at":doc["created_at"],"evidence_class":kind,"schema_version":doc["schema_version"],
                "plan_git_blob":doc.get("plan_git_blob"),"plan_digest":doc.get("plan_digest"),
                "tested_sha":doc.get("tested_sha"),"exit_code":doc.get("exit_code"),
                "items":rows,"integrity_verified":all(i["status"]=="verified" for i in rows),
                "visual_note":doc.get("visual_note","")}

def index(root,project):
    """Read-only scan, bounded, with explicit invalid entries rather than silent omission."""
    _project(project)
    out=[]
    with _dir(root,(project,)) as pfd:
        tasks=sorted(os.listdir(pfd))
        if len(tasks)>MAX_RUNS:raise ValueError("too many task entries")
        for task in tasks:
            try:
                plans._task_id(task)
                with _dir(root,(project,task)) as tfd:runs=sorted(os.listdir(tfd))
            except (OSError,ValueError):out.append({"task":task,"status":"invalid_task_directory"});continue
            for run in runs:
                if len(out)>=MAX_RUNS:raise ValueError("index limit exceeded")
                try:out.append(inspect(root,project,task,run))
                except (OSError,ValueError,KeyError,TypeError,OverflowError):
                    out.append({"task":task,"run_id":run,"status":"invalid_manifest"})
    return out

def complete_test(db,root,run_id,generation,scope,args,*,trusted_manifest_digest,now):
    """Verify a v2 test receipt against exact scope and persist completion atomically.

    trusted_manifest_digest must come from an authenticated test adapter, not
    a model/user assertion. Legacy v1 bootstrap manifests cannot complete tasks.
    """
    bindings._project(run_id);plans._digest(trusted_manifest_digest);broker._time(now)
    if type(generation) is not int or generation<1:raise ValueError("invalid generation")
    if scope.action!="project.test" or not isinstance(args,dict) or set(args)!={"tested_sha"} or broker.arguments_digest(args)!=scope.args_digest:
        raise ValueError("unsupported test scope")
    sha=args["tested_sha"]
    if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}",sha):raise ValueError("invalid tested SHA")
    sd=scope.digest()
    evidence=inspect(root,scope.project_id,scope.task_id,run_id)
    if (evidence["schema_version"]!=2 or evidence["manifest_digest"]!=trusted_manifest_digest
        or not evidence["integrity_verified"] or evidence["plan_digest"]!=scope.plan_digest
        or evidence["tested_sha"]!=sha or type(evidence["exit_code"]) is not int or evidence["exit_code"]!=0
        or not any(i["kind"]=="test_evidence" and i["size"]>0 for i in evidence["items"])):
        raise ValueError("test evidence missing, invalid or mismatched")
    broker._ready(db)
    with registry.transaction(db):
        row=db.execute("""SELECT r.generation,r.state,r.lease_until,r.project_id,r.plan_digest,r.task_id,
                           i.scope_digest,i.action FROM scheduler_runs r JOIN scheduler_intents i USING(run_id)
                           WHERE r.run_id=?""",(run_id,)).fetchone()
        if not row or row[0]!=generation or row[3:]!=(scope.project_id,scope.plan_digest,scope.task_id,sd,"project.test"):
            raise ValueError("run scope mismatch")
        if row[1]=="completed":
            old=db.execute("SELECT manifest_digest,tested_sha FROM verified_results WHERE run_id=?",(run_id,)).fetchone()
            if old!=(trusted_manifest_digest,sha):raise ValueError("completion conflict or legacy receipt")
            return False
        if row[2]<=now:raise ValueError("expired claim requires reconciliation")
        if plans._active(db,scope.project_id)!=scope.plan_digest:raise ValueError("stale revision")
        if db.execute("UPDATE scheduler_intents SET state='reconciled' WHERE run_id=? AND state='prepared'",(run_id,)).rowcount!=1:
            raise RuntimeError("missing prepared intent")
        db.execute("INSERT INTO verified_results VALUES (?,?,?,?)",(run_id,trusted_manifest_digest,sha,now))
        db.execute("UPDATE scheduler_runs SET state='completed',evidence_digest=? WHERE run_id=?",(trusted_manifest_digest,run_id))
        return True

def projection(db,project_id,*,root,now):
    """Read coherent ledger snapshot; legacy receipts remain explicitly unverified."""
    bindings._project(project_id);broker._time(now);broker._ready(db)
    with registry.transaction(db):
        rev=plans._active(db,project_id)
        if not rev:return {"plan_digest":None,"next_task":None,"runs":[],"status":"no_active_plan"}
        doc=plans._read(db,project_id,rev)
        rows=db.execute("""SELECT r.run_id,r.task_id,r.state,r.lease_until,v.manifest_digest,v.tested_sha
                          FROM scheduler_runs r LEFT JOIN verified_results v USING(run_id)
                          WHERE r.project_id=? AND r.plan_digest=? ORDER BY r.generation""",(project_id,rev)).fetchall()
        verified=set()
        for r in rows:
            if r[2]!="completed" or not r[4]:continue
            try:
                e=inspect(root,project_id,r[1],r[0])
                if e["integrity_verified"] and e["manifest_digest"]==r[4] and e["tested_sha"]==r[5] and e["plan_digest"]==rev:
                    verified.add(r[1])
            except (OSError,ValueError,KeyError,TypeError,OverflowError):pass
        unresolved=any(r[2]=="claimed" or (r[2]=="completed" and r[1] not in verified) for r in rows)
        paused=bool(db.execute("SELECT 1 FROM scheduler_pauses WHERE project_id=?",(project_id,)).fetchone())
        nxt=next((t["id"] for t in doc["tasks"] if t["id"] not in verified and set(t["depends_on"])<=verified),None)
        status="paused" if paused else "reconciliation_required" if unresolved else "eligible" if nxt else "all_tasks_recorded"
        return {"plan_digest":rev,"next_task":nxt if status=="eligible" else None,"status":status,
                "verified_receipt_count":len(verified),"total_tasks":len(doc["tasks"]),
                "runs":[{"run_id":r[0],"task_id":r[1],"status":("receipt_verified" if r[1] in verified else "unverified_completion") if r[2]=="completed" else ("expired_claim" if r[3]<=now else "claimed"),
                         "manifest_digest":r[4],"tested_sha":r[5],"agent_running":False} for r in rows]}
