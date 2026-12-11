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

def history(root):
    """Read-only bounded history; missing storage never creates a database."""
    try:
        path=checked_path(root)
        if not path.exists():
            return {"state":"not_initialized","records":[],"truncated":False}
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            rows=db.execute("SELECT payload FROM handoffs ORDER BY rowid DESC LIMIT ?",(HISTORY_LIMIT+1,)).fetchall()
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
        return {"state":"available","records":records,"truncated":len(rows)>HISTORY_LIMIT}
    except FileNotFoundError:
        return {"state":"not_initialized","records":[],"truncated":False}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):
        return {"state":"unavailable","records":[],"truncated":False}
