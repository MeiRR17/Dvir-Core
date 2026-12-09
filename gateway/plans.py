"""Planner/executor handoff: immutable, validated plans and local execution ledger.

This module never executes a command, grants filesystem access, or approves
a merge. The trusted ChatGPT controller records review and test evidence.
A plan is not an authorization to perform side effects.
"""
import contextlib, hashlib, json, os, pathlib, re, time, uuid, fcntl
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
    with l.open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield p
def write(p,d):
    tmp=p.with_suffix(".tmp");tmp.write_text(json.dumps(d,ensure_ascii=False));os.chmod(tmp,0o600);tmp.replace(p)
def read(p):
    d=json.loads(p.read_text())
    if digest(d["plan"])!=d["plan_hash"]:raise ValueError("plan integrity mismatch")
    return d
def plan_create(plan, planner, project):
    validate_plan(plan);string(planner,120);string(project,120)
    pid=str(uuid.uuid4())
    d={"plan_id":pid,"plan_hash":digest(plan),"plan":plan,"planner":planner,"project":project,
       "status":"draft","review":None,"created_at":time.time(),
       "steps":{s["id"]:{"status":"pending","evidence":[]} for s in plan["steps"]}}
    with locked(pid) as p:write(p,d)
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
        d["status"]="approved";d["authorization_note"]=authorization;d["approved_at"]=time.time()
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
        if d["status"]!="executing" or d["steps"].get(step_id,{}).get("status")!="running":raise ValueError("step not running")
        s=next(x for x in d["plan"]["steps"] if x["id"]==step_id)
        if not isinstance(evidence,dict) or not evidence:raise ValueError("test evidence required")
        for k,v in evidence.items():string(k);string(v,8000)
        if outcome=="done" and set(evidence)!=set(s["acceptance_tests"]):raise ValueError("evidence for every acceptance test required")
        d["steps"][step_id].update(status=outcome,evidence=evidence,finished_at=time.time())
        if outcome=="failed":d["status"]="blocked"
        elif all(x["status"]=="done" for x in d["steps"].values()):d["status"]="completed"
        write(p,d);return d
