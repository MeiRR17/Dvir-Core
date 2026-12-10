"""A03: immutable plan drafts, approval records and revision activation.

Trusted callers must verify approval provenance and project bindings. This is
not a permission broker. Revision activation grants no external action.
"""
import hashlib
import json
import re
import registry
import bindings

def _digest(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{64}",value):
        raise ValueError("invalid plan digest")
    return value

def _task_id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",value):
        raise ValueError("invalid task id")
    return value

def normalize(tasks):
    if not isinstance(tasks,list) or not 1<=len(tasks)<=10000:
        raise ValueError("invalid task list")
    by_id={}
    required={"id","title","depends_on","acceptance","rollback"}
    for t in tasks:
        if not isinstance(t,dict) or set(t)!=required:
            raise ValueError("invalid task contract")
        ident=_task_id(t["id"])
        if ident in by_id:raise ValueError("duplicate task")
        deps=t["depends_on"]
        if not isinstance(deps,list) or len(deps)>10000:
            raise ValueError("invalid dependencies")
        deps=[_task_id(d) for d in deps]
        if len(set(deps))!=len(deps) or ident in deps:raise ValueError("duplicate or self dependency")
        by_id[ident]={"id":ident,"title":registry._text(t["title"],2000),
                      "depends_on":sorted(deps),"acceptance":registry._text(t["acceptance"],16000),
                      "rollback":registry._text(t["rollback"],16000)}
    if any(d not in by_id for t in by_id.values() for d in t["depends_on"]):
        raise ValueError("missing dependency")
    import heapq
    indegree={i:len(t["depends_on"]) for i,t in by_id.items()}
    children={i:[] for i in by_id}
    for i,t in by_id.items():
        for d in t["depends_on"]:children[d].append(i)
    ready=[i for i,n in indegree.items() if n==0];heapq.heapify(ready)
    order=[]
    while ready:
        i=heapq.heappop(ready);order.append(i)
        for c in children[i]:
            indegree[c]-=1
            if indegree[c]==0:heapq.heappush(ready,c)
    if len(order)!=len(by_id):raise ValueError("cyclic plan")
    return [by_id[i] for i in order]

def _canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def _ready(db):
    registry.configure(db)
    if db.execute("PRAGMA user_version").fetchone()[0]!=registry.SCHEMA_VERSION:
        raise RuntimeError("migrate first")

def _read(db,project_id,digest):
    row=db.execute("SELECT document FROM plan_revisions WHERE project_id=? AND digest=?",
                   (project_id,digest)).fetchone()
    if not row:raise ValueError("unknown revision")
    if hashlib.sha256(row[0].encode("utf-8")).hexdigest()!=digest:
        raise RuntimeError("revision integrity mismatch")
    return json.loads(row[0])

def import_draft(db,project_id,tasks,*,source_ref,parent_digest=None):
    project_id=bindings._project(project_id)
    if parent_digest is not None:_digest(parent_digest)
    doc={"schema_version":1,"project_id":project_id,"parent_digest":parent_digest,
         "source_ref":registry._text(source_ref,512),"tasks":normalize(tasks)}
    encoded=_canonical(doc)
    if len(encoded.encode("utf-8"))>8*1024*1024:raise ValueError("plan exceeds size limit")
    digest=hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    _ready(db)
    with registry.transaction(db):
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone():
            raise ValueError("unknown project")
        if parent_digest is not None:_read(db,project_id,parent_digest)
        found=db.execute("SELECT document FROM plan_revisions WHERE project_id=? AND digest=?",(project_id,digest)).fetchone()
        if found:
            if found[0]!=encoded:raise RuntimeError("revision integrity mismatch")
        else:
            db.execute("INSERT INTO plan_revisions(project_id,digest,parent_digest,document) VALUES (?,?,?,?)",
                       (project_id,digest,parent_digest,encoded))
    return digest

def approve(db,project_id,digest,*,approval_ref):
    project_id=bindings._project(project_id);_digest(digest)
    approval_ref=registry._text(approval_ref,512)
    _ready(db)
    with registry.transaction(db):
        _read(db,project_id,digest)
        row=db.execute("SELECT approval_ref FROM plan_approvals WHERE project_id=? AND digest=?",(project_id,digest)).fetchone()
        if row:
            if row[0]!=approval_ref:raise ValueError("immutable approval conflict")
            return False
        db.execute("INSERT INTO plan_approvals(project_id,digest,approval_ref) VALUES (?,?,?)",(project_id,digest,approval_ref))
        return True

def _active(db,project_id):
    row=db.execute("SELECT digest FROM active_plans WHERE project_id=?",(project_id,)).fetchone()
    return row[0] if row else None

def activate(db,project_id,digest,*,expected_base):
    """Compare-and-set active revision. No carry-over of task completion or grants."""
    project_id=bindings._project(project_id);_digest(digest)
    if expected_base is not None:_digest(expected_base)
    _ready(db)
    with registry.transaction(db):
        doc=_read(db,project_id,digest)
        if _active(db,project_id)!=expected_base:raise ValueError("stale base revision")
        if digest==expected_base:return False
        if db.execute("SELECT 1 FROM scheduler_runs WHERE project_id=? AND state='claimed'",(project_id,)).fetchone():
            raise ValueError("unresolved run prevents revision activation")
        if doc["parent_digest"]!=expected_base:raise ValueError("successor base mismatch")
        if not db.execute("SELECT 1 FROM plan_approvals WHERE project_id=? AND digest=?",(project_id,digest)).fetchone():
            raise ValueError("draft is not approved")
        db.execute("INSERT INTO active_plans(project_id,digest) VALUES (?,?) ON CONFLICT(project_id) DO UPDATE SET digest=excluded.digest",(project_id,digest))
        return True

def active_document(db,project_id,*,expected_digest):
    """Read exact active plan snapshot; future broker must recheck in its claim transaction."""
    project_id=bindings._project(project_id);_digest(expected_digest)
    _ready(db)
    with registry.transaction(db):
        if _active(db,project_id)!=expected_digest:raise ValueError("stale or inactive revision")
        return _read(db,project_id,expected_digest)
