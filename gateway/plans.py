"""Planner/executor handoff: immutable, validated plans and local execution ledger.

This module never executes a command, grants filesystem access, or approves
a merge. The trusted ChatGPT controller records review and test evidence.
A plan is not an authorization to perform side effects.
"""
import contextlib, hashlib, json, os, pathlib, re, time, uuid, fcntl, stat, tempfile
import runtime as r

ID=re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")
FIELDS={"id","action","dependencies","acceptance_tests","expected_files","rollback"}
def string(v,maxlen=4000):
    if not isinstance(v,str) or not v.strip() or len(v)>maxlen:raise ValueError("invalid text field")
    return v
def strings(v,limit=20):
    if not isinstance(v,list) or len(v)>limit:raise ValueError("invalid list")
    return [string(x) for x in v]
def validate_plan(plan):
    if not isinstance(plan,dict) or set(plan)!={"goal","steps"}:raise ValueError("plan must contain goal and steps")
    string(plan["goal"])
    steps=plan["steps"]
    if not isinstance(steps,list) or not 1<=len(steps)<=100:raise ValueError("1..100 steps required")
    seen=set()
    for s in steps:
        if not isinstance(s,dict) or set(s)!=FIELDS:raise ValueError("all step fields required")
        if not isinstance(s["id"],str) or not ID.fullmatch(s["id"]) or s["id"] in seen:raise ValueError("invalid or duplicate step ID")
        string(s["action"]);string(s["rollback"])
        deps=strings(s["dependencies"],100)
        if len(deps)!=len(set(deps)) or not set(deps)<=seen:raise ValueError("dependencies must reference earlier distinct steps")
        tests=strings(s["acceptance_tests"])
        if not tests or len(tests)!=len(set(tests)):raise ValueError("unique acceptance tests required")
        for f in strings(s["expected_files"]):
            p=pathlib.PurePosixPath(f)
            if p.is_absolute() or ".." in p.parts or "\\" in f or f in (".",""):raise ValueError("expected files must be relative")
        seen.add(s["id"])
    if len(json.dumps(plan).encode())>128000:raise ValueError("plan exceeds size limit")
    return plan
def digest(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def paths(pid):
    r.setup()
    d=r.ROOT/"plans";d.mkdir(mode=0o700,exist_ok=True)
    key=str(uuid.UUID(pid))
    return d/(key+".json"),d/(key+".lock")
@contextlib.contextmanager
def locked(pid):
    p,l=paths(pid)
    fd=os.open(l,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid plan lock")
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield p
MAX_RECORD_BYTES=2*1024*1024
def write(p,d):
    raw=json.dumps(d,ensure_ascii=False,allow_nan=False).encode()
    if len(raw)>MAX_RECORD_BYTES:raise ValueError("Plan record exceeds limit")
    fd,tmp=tempfile.mkstemp(prefix=".plan-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(raw)
        os.replace(tmp,p)
    finally:pathlib.Path(tmp).unlink(missing_ok=True)
def read(p):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>MAX_RECORD_BYTES:raise ValueError("Invalid plan record")
        raw=f.read(MAX_RECORD_BYTES+1)
    if len(raw)>MAX_RECORD_BYTES:raise ValueError("Plan record exceeds limit")
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get("plan_id")!=p.stem:raise ValueError("Plan identity mismatch")
    validate_plan(d["plan"])
    if digest(d["plan"])!=d["plan_hash"]:raise ValueError("plan integrity mismatch")
    if "remediation_origin" in d:
        origin=d["remediation_origin"]
        if (not isinstance(origin,dict) or set(origin)!={"finding_fingerprint","offset"} or
            d.get("planner")!="gateway-remediation" or
            remediation_draft_id(d["project"],origin["finding_fingerprint"],origin["offset"])!=d["plan_id"]):
            raise ValueError("Invalid remediation origin")
    if not isinstance(d.get("steps"),dict) or set(d["steps"])!={x["id"] for x in d["plan"]["steps"]}:raise ValueError("Step ledger mismatch")
    for entry in d["steps"].values():
        assignment=entry.get("assignment") if isinstance(entry,dict) else None
        if assignment is not None:
            if (not isinstance(assignment,dict) or set(assignment)!={"agent","revision","updated_at"}
                or assignment["agent"] not in ("chatgpt","claude","codex",None)
                or not isinstance(assignment["revision"],str) or not re.fullmatch(r"[0-9a-f]{32}",assignment["revision"])
                or type(assignment["updated_at"]) not in (int,float)):
                raise ValueError("Invalid coordination assignment")
        if not isinstance(entry,dict) or entry.get("status") not in ("pending","running","done","failed"):raise ValueError("Invalid step state")
    if d.get("status") in ("reviewed","approved","executing","completed","blocked"):
        review=d.get("review")
        if not isinstance(review,dict) or review.get("decision")!="accepted" or review.get("plan_hash")!=d["plan_hash"] or review.get("reviewer")==d.get("planner"):raise ValueError("Review identity mismatch")
    return d
def plan_create(plan, planner, project):
    validate_plan(plan);string(planner,120);string(project,120)
    pid=str(uuid.uuid4())
    d={"plan_id":pid,"plan_hash":digest(plan),"plan":plan,"planner":planner,"project":project,
       "status":"draft","review":None,"created_at":time.time(),
       "steps":{s["id"]:{"status":"pending","evidence":[]} for s in plan["steps"]}}
    with locked(pid) as p:write(p,d)
    return d
def remediation_draft_id(project, fingerprint, offset):
    if not re.fullmatch(r"[0-9a-f]{64}",fingerprint) or type(offset) is not int or offset<0:
        raise ValueError("Invalid remediation identity")
    return str(uuid.uuid5(uuid.NAMESPACE_URL,"dvir-remediation:"+json.dumps([project,fingerprint,offset],ensure_ascii=False)))

def plan_create_remediation_draft(plan, project, fingerprint, offset):
    """Idempotent draft creation only; never review, approve, claim or launch."""
    validate_plan(plan);string(project,120)
    pid=remediation_draft_id(project,fingerprint,offset)
    origin={"finding_fingerprint":fingerprint,"offset":offset}
    with locked(pid) as p:
        if p.exists():
            d=read(p)
            if d["project"]!=project or d["plan_hash"]!=digest(plan) or d.get("remediation_origin")!=origin:
                raise ValueError("Existing plan identity mismatch")
            return d
        d={"plan_id":pid,"plan_hash":digest(plan),"plan":plan,"planner":"gateway-remediation",
           "project":project,"status":"draft","review":None,"created_at":time.time(),
           "remediation_origin":origin,
           "steps":{s["id"]:{"status":"pending","evidence":[]} for s in plan["steps"]}}
        write(p,d)
        return d

def plan_get(plan_id):
    with locked(plan_id) as p:return read(p)
def plan_review(plan_id, reviewer, decision, findings):
    string(reviewer,120);string(findings,8000)
    if decision not in ("accepted","changes_required"):raise ValueError("invalid decision")
    with locked(plan_id) as p:
        d=read(p)
        if d["status"] not in ("draft","reviewed","changes_required"):raise ValueError("plan no longer reviewable")
        if reviewer==d["planner"]:raise ValueError("independent reviewer required")
        d["review"]={"reviewer":reviewer,"decision":decision,"findings":findings,"plan_hash":d["plan_hash"],"at":time.time()}
        d["status"]="reviewed" if decision=="accepted" else "changes_required"
        write(p,d);return d
def plan_approve(plan_id, plan_hash, authorization):
    string(authorization,2000)
    with locked(plan_id) as p:
        d=read(p)
        if d["status"]!="reviewed" or d["plan_hash"]!=plan_hash:raise ValueError("matching independently reviewed plan required")
        d["status"]="approved";d["authorization_note"]=authorization;d["approved_at"]=time.time();d["approval_scope"]="ledger_only"
        write(p,d);return d
def plan_next(plan_id):
    with locked(plan_id) as p:
        d=read(p)
        if d["status"] not in ("approved","executing"):return {"status":d["status"],"ready":[]}
        return {"status":d["status"],"ready":[s for s in d["plan"]["steps"] if d["steps"][s["id"]]["status"]=="pending" and all(d["steps"][x]["status"]=="done" for x in s["dependencies"])]}
def plan_claim(plan_id, step_id, executor):
    string(executor,120)
    with locked(plan_id) as p:
        d=read(p)
        if d["status"] not in ("approved","executing"):raise ValueError("plan not approved")
        s=next((x for x in d["plan"]["steps"] if x["id"]==step_id),None)
        if not s or d["steps"][step_id]["status"]!="pending" or any(d["steps"][x]["status"]!="done" for x in s["dependencies"]):raise ValueError("step not ready")
        d["steps"][step_id].update(status="running",executor=executor,claimed_at=time.time())
        d["status"]="executing";write(p,d);return s
def plan_finish_step(plan_id, step_id, outcome, evidence):
    if outcome not in ("done","failed"):raise ValueError("invalid outcome")
    with locked(plan_id) as p:
        d=read(p)
        if d["status"] not in ("executing","blocked") or d["steps"].get(step_id,{}).get("status")!="running":raise ValueError("step not running")
        s=next(x for x in d["plan"]["steps"] if x["id"]==step_id)
        if not isinstance(evidence,dict) or not evidence or len(evidence)>20:raise ValueError("test evidence required")
        for k,v in evidence.items():string(k);string(v,8000)
        if outcome=="done" and set(evidence)!=set(s["acceptance_tests"]):raise ValueError("evidence for every acceptance test required")
        d["steps"][step_id].update(status=outcome,evidence=evidence,finished_at=time.time())
        if outcome=="failed":d["status"]="blocked"
        elif d["status"]!="blocked" and all(x["status"]=="done" for x in d["steps"].values()):d["status"]="completed"
        write(p,d);return d

# Coordination is scheduling metadata, never an execution grant.
def assign_step(plan_id, step_id, agent, expected_revision, expected_plan_hash):
    if agent not in ("chatgpt","claude","codex",None):
        raise ValueError("unknown agent")
    if expected_revision is not None and (not isinstance(expected_revision,str) or not re.fullmatch(r"[0-9a-f]{32}",expected_revision)):
        raise ValueError("invalid assignment revision")
    with locked(plan_id) as path:
        d=read(path)
        if d["plan_hash"]!=expected_plan_hash:
            raise ValueError("plan changed")
        entry=d["steps"].get(step_id)
        if entry is None or entry["status"]!="pending" or d["status"] not in ("draft","changes_required","reviewed","approved","executing"):
            raise ValueError("only pending steps in open plans may be assigned")
        current=entry.get("assignment") or {}
        if current.get("revision")!=expected_revision:
            raise ValueError("assignment changed; refresh before retrying")
        entry["assignment"]={"agent":agent,"revision":uuid.uuid4().hex,"updated_at":time.time()}
        write(path,d)
        return {"plan_id":d["plan_id"],"step_id":step_id,"assignment":entry["assignment"],"execution_authorized":False}
