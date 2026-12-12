"""Local delegated development inbox. Explicit owner/controller dispatch, no automatic inference.
Task reports are unverified claims. The existing plan ledger remains authoritative.
"""
import json, os, pathlib, sqlite3, stat, time, uuid
from contextlib import closing
import runtime
import projects

AGENTS=("chatgpt","claude","codex")
ROADMAPS=("AGENTS.md","CLAUDE.md","README.md","ROADMAP.md","PLAN.md","TASKS.md","docs/ROADMAP.md","docs/PLAN.md","gateway/LOCAL_INTEGRATION_ROADMAP.md")
def project_root(name):
    if not isinstance(name,str) or not name or pathlib.Path(name).name!=name or name in (".",".."):raise ValueError("Invalid project")
    base=projects.BASE.resolve(strict=True)
    raw=base/name
    if raw.is_symlink():raise ValueError("Symlink project")
    root=raw.resolve(strict=True)
    if root.parent!=base or not root.is_dir():raise ValueError("Project outside workspace")
    # Workflow has its separate source checkout.
    if name=="DvirWorkflow" and (root/"source/.git").exists():
        child=root/"source"
        if child.is_symlink():raise ValueError("Symlink source")
        root=child.resolve(strict=True)
        if root.parent!=raw:raise ValueError("Invalid source")
    if not (root/".git").exists():raise ValueError("Git checkout required")
    return root

def context_paths(root):
    rows=[]
    for rel in ROADMAPS:
        p=root/rel
        try:
            resolved=p.resolve(strict=True)
            if root not in resolved.parents or resolved!=p or not p.is_file():continue
            rows.append(rel)
        except (OSError,RuntimeError):continue
    return rows

def db():
    runtime.setup()
    root=runtime.ROOT
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Unsafe state")
    path=root/"delegated-work.sqlite"
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);os.close(fd)
    except FileExistsError:pass
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:raise ValueError("Unsafe inbox")
    conn=sqlite3.connect(path,timeout=5)
    conn.execute("CREATE TABLE IF NOT EXISTS work (id TEXT PRIMARY KEY, agent TEXT NOT NULL, state TEXT NOT NULL, revision TEXT NOT NULL, payload TEXT NOT NULL)")
    return conn

def text(v,limit):
    if not isinstance(v,str) or not v.strip() or len(v)>limit:raise ValueError("Invalid text")
    return v

def dispatch(project,agent,goal,acceptance):
    """Called by owner/controller, not exposed as an agent write tool."""
    if agent not in AGENTS:raise ValueError("Invalid agent")
    text(goal,4000)
    if not isinstance(acceptance,list) or not 1<=len(acceptance)<=20:raise ValueError("Acceptance criteria required")
    for v in acceptance:text(v,1000)
    root=project_root(project)
    item={"id":str(uuid.uuid4()),"project":project,"project_root":str(root),"agent":agent,"goal":goal,
          "acceptance":acceptance,"roadmap_paths":context_paths(root),"state":"queued","revision":uuid.uuid4().hex,
          "created_at":time.time(),"report":None,"execution_verified":False,
          "note":"Read current project instructions and plan before editing. Work only in the named project; respect native client permissions and provider admission. Do not merge main or publish private content. Report evidence for independent review."}
    with closing(db()) as conn,conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT count(*) FROM work").fetchone()[0]>=10000:raise ValueError("Inbox capacity reached")
        conn.execute("INSERT INTO work VALUES (?,?,?,?,?)",(item["id"],agent,item["state"],item["revision"],json.dumps(item,ensure_ascii=False)))
    return item

def inbox(agent=None):
    if agent is not None and agent not in AGENTS:raise ValueError("Invalid agent")
    with closing(db()) as conn:
        rows=conn.execute("SELECT payload FROM work"+(" WHERE agent=?" if agent else "")+" ORDER BY rowid DESC LIMIT 100",(agent,) if agent else ()).fetchall()
    # List metadata only, retrieve the selected task explicitly.
    return {"tasks":[{k:v for k,v in json.loads(row[0]).items() if k not in ("goal","acceptance","report","project_root","roadmap_paths","note")} for row in rows],"coverage":"latest_100"}

def task(task_id):
    task_id=str(uuid.UUID(task_id))
    with closing(db()) as conn:
        row=conn.execute("SELECT payload FROM work WHERE id=?",(task_id,)).fetchone()
    if not row:raise ValueError("Unknown task")
    return json.loads(row[0])

def transition(task_id,expected_revision,state,report=None):
    task_id=str(uuid.UUID(task_id))
    if state not in ("received","reported","blocked"):raise ValueError("Invalid state")
    if state=="received":
        if report is not None:raise ValueError("Unexpected report")
    else:text(report,8000)
    with closing(db()) as conn,conn:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT payload FROM work WHERE id=?",(task_id,)).fetchone()
        if not row:raise ValueError("Unknown task")
        item=json.loads(row[0])
        if item["revision"]!=expected_revision:raise ValueError("Stale revision")
        if state not in {"queued":{"received","blocked"},"received":{"reported","blocked"}}.get(item["state"],set()):raise ValueError("Invalid transition")
        item.update(state=state,revision=uuid.uuid4().hex,report=report,updated_at=time.time(),execution_verified=False)
        conn.execute("UPDATE work SET state=?,revision=?,payload=? WHERE id=?",(state,item["revision"],json.dumps(item,ensure_ascii=False),task_id))
    return item
