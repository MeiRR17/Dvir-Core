"""Bounded read-only plan ledger projection, not an execution authorization."""
import hashlib,json,math,os,stat,time,uuid
from pathlib import Path
from collections import Counter
STATES={"draft","reviewed","changes_required","approved","executing","completed","blocked"}
STEP_STATES={"pending","running","done","failed"}
MAX_BYTES=2*1024*1024
def read_record(p):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>MAX_BYTES:raise ValueError("record")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("size")
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get("plan_id")!=str(uuid.UUID(p.stem)):raise ValueError("identity")
    plan=d["plan"]
    h=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
    if h!=d["plan_hash"]:raise ValueError("hash")
    steps=plan["steps"];ledger=d["steps"];status=d["status"]
    if status not in STATES or not isinstance(steps,list) or not 1<=len(steps)<=100 or not isinstance(ledger,dict):raise ValueError("schema")
    ids=[s["id"] for s in steps]
    if len(set(ids))!=len(ids) or set(ids)!=set(ledger):raise ValueError("steps")
    counts=Counter()
    seen=set();ready=0
    for s in steps:
        key=s["id"];deps=s["dependencies"];state=ledger[key]["status"]
        if not isinstance(deps,list) or not set(deps)<=seen or state not in STEP_STATES:raise ValueError("step state")
        counts[state]+=1
        if state=="pending" and status in ("approved","executing") and all(ledger[x]["status"]=="done" for x in deps):ready+=1
        seen.add(key)
    review=d.get("review")
    reviewed=bool(isinstance(review,dict) and review.get("decision")=="accepted" and review.get("plan_hash")==h and isinstance(review.get("reviewer"),str) and review["reviewer"]!=d.get("planner"))
    if status in ("reviewed","approved","executing","completed","blocked") and not reviewed:raise ValueError("review")
    ts=d.get("created_at")
    ts=ts if type(ts) in (int,float) and math.isfinite(ts) and 0<=ts<=time.time() else None
    project=d.get("project")
    return {"project_class":project if project in ("Dvir-Core","synthetic") else "other",
            "status":status,"created_at":ts,"steps":len(steps),"step_counts":{s:counts[s] for s in sorted(STEP_STATES)},
            "ready":ready,"review_record_matches":reviewed,
            "approval_scope":"ledger_only" if d.get("approval_scope")=="ledger_only" else "legacy_or_unrecorded"}
def snapshot(root=None):
    root=Path(root) if root is not None else Path.home()/".local/share/dvir-agent-gateway/plans"
    try:
        if not root.is_dir() or root.is_symlink():return None
        paths=sorted(root.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    except OSError:return None
    rows=[];skipped=0
    for p in paths[:100]:
        try:rows.append(read_record(p))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):skipped+=1
    return {"observed_at":time.time(),"sampled":len(rows),"skipped":skipped,"partial":len(paths)>100,
            "status_counts":dict(Counter(r["status"] for r in rows)),"recent":rows[:20],
            "authorization":"ledger_only_not_execution","controller_identity":"not_independently_authenticated"}
