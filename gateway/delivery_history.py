"""Private, bounded local delivery history. No upload, deletion or execution."""
import hashlib
import io
import json
import os
import pathlib
import sqlite3
import stat
import zipfile
from contextlib import closing
from datetime import datetime,timezone
from delivery_archive import build_archive
from delivery_validator import inspect_archive,strict_json,MAX_ARCHIVE
from development_cycles import compare_cycles
from delivery_manifest import build_delivery

MAX_RECORDS=20
MAX_STORAGE=512*1024*1024

def checked_path(root):
    root=pathlib.Path(root)
    st=root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Private root required")
    path=root/"delivery-history.sqlite"
    try:st=path.lstat()
    except FileNotFoundError:return path
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
        raise ValueError("Private registry required")
    return path

def read_db(root):
    return sqlite3.connect(checked_path(root).absolute().as_uri()+"?mode=ro",uri=True,timeout=2)

def save(root,snapshot,project):
    raw=build_archive(root,snapshot,project)
    report=inspect_archive(io.BytesIO(raw))
    if report["state"]!="consistent_with_recorded_digests":
        raise ValueError("Generated archive rejected")
    digest=report["archive_sha256"]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest=strict_json(z.read("manifest.json"))
        index=strict_json(z.read("artifact-index.json"))
    if manifest["project"]!=project:raise ValueError("Project mismatch")
    metadata={"project":project,"sha256":digest,"byte_length":len(raw),
              "saved_at_utc":datetime.now(timezone.utc).isoformat(),
              "generated_at_utc":manifest["generated_at_utc"],
              "included_files":index["included_files"],
              "omitted_artifacts":report["omitted_artifacts"],
              "entries":index["entries"],"delivery_authorized":False}
    path=checked_path(root)
    try:
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600)
        os.close(fd)
    except FileExistsError:pass
    path=checked_path(root)
    with closing(sqlite3.connect(path,timeout=3)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS deliveries (id INTEGER PRIMARY KEY, project TEXT NOT NULL, sha256 TEXT UNIQUE NOT NULL, metadata TEXT NOT NULL, payload BLOB NOT NULL)")
        previous=db.execute("SELECT id,metadata FROM deliveries WHERE sha256=?",(digest,)).fetchone()
        if previous:return dict(json.loads(previous[1]),delivery_id=previous[0])
        count,size=db.execute("SELECT count(*),coalesce(sum(length(payload)),0) FROM deliveries").fetchone()
        if count>=MAX_RECORDS or size+len(raw)>MAX_STORAGE:raise ValueError("History capacity reached")
        cursor=db.execute("INSERT INTO deliveries(project,sha256,metadata,payload) VALUES(?,?,?,?)",
                          (project,digest,json.dumps(metadata,ensure_ascii=False),raw))
        return dict(metadata,delivery_id=cursor.lastrowid)

def history(root):
    try:
        if not checked_path(root).exists():return {"state":"not_initialized","records":[]}
        with closing(read_db(root)) as db:
            rows=db.execute("SELECT id,metadata,length(payload) FROM deliveries ORDER BY id DESC LIMIT ?",(MAX_RECORDS+1,)).fetchall()
        if len(rows)>MAX_RECORDS:raise ValueError("Registry limit")
        records=[]
        for ident,raw,size in rows:
            if len(raw.encode())>256*1024:raise ValueError("Metadata limit")
            item=json.loads(raw)
            if item["byte_length"]!=size or item["delivery_authorized"] is not False:raise ValueError("Invalid registry")
            records.append({k:item[k] for k in ("project","sha256","byte_length","saved_at_utc","generated_at_utc","included_files","omitted_artifacts")} | {"delivery_id":ident})
        return {"state":"available","records":records,"max_records":MAX_RECORDS,"max_storage_bytes":MAX_STORAGE}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):
        return {"state":"unavailable","records":[]}

def load(root,project,ident):
    if type(ident) is not int or ident<=0 or not isinstance(project,str) or not 1<=len(project)<=120:
        raise ValueError("Invalid selection")
    with closing(read_db(root)) as db:
        row=db.execute("SELECT sha256,metadata,length(payload),payload FROM deliveries WHERE id=? AND project=? AND length(payload)<=?",
                       (ident,project,MAX_ARCHIVE)).fetchone()
    if not row:raise ValueError("Delivery unavailable")
    digest,metadata,size,raw=row
    item=json.loads(metadata)
    if item["project"]!=project or item["sha256"]!=digest or item["byte_length"]!=size:
        raise ValueError("Registry mismatch")
    result=inspect_archive(io.BytesIO(raw),digest)
    if result["state"]!="consistent_with_recorded_digests":raise ValueError("Stored archive integrity failure")
    return raw

def compare(root,project,older,newer):
    if type(older) is not int or type(newer) is not int or older>=newer:raise ValueError("Select ordered versions")
    def entries(ident):
        raw=load(root,project,ident)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            manifest=strict_json(z.read("manifest.json"))
            idx=strict_json(z.read("artifact-index.json"))
        if manifest["project"]!=project:raise ValueError("Project mismatch")
        return manifest,{(e["run_id"],e["evidence_id"]):e for e in idx["entries"]}
    old_manifest,a=entries(older)
    new_manifest,b=entries(newer)
    rows=[]
    for key in sorted(a.keys()|b.keys()):
        old,new=a.get(key),b.get(key)
        if old is None:state="newly_listed"
        elif new is None:state="not_listed_in_newer"
        elif (old["plan_id"],old["step_id"])!=(new["plan_id"],new["step_id"]):state="scope_changed"
        elif old["state"]==new["state"]=="bytes_verified":
            state="same_digest" if old["sha256"]==new["sha256"] else "digest_changed"
        else:state="recorded_state_changed" if old["state"]!=new["state"] else "same_omission"
        rows.append({"run_id":key[0],"evidence_id":key[1],"state":state,
                     "older_state":old["state"] if old else None,"newer_state":new["state"] if new else None})
    return {"project":project,"older":older,"newer":newer,"rows":rows,
            "archive_digests_rechecked":True,"semantic_validation":False,
            "delivery_authorized":False,"execution_authorized":False,
            "absence_proves_removal":False,"cycle_analysis":compare_cycles(old_manifest,new_manifest)}

def compare_current(root,snapshot,project,delivery_id):
    """Explicitly compare the selected latest saved archive with current metadata."""
    history_state=snapshot["delivery_history"]
    if history_state["state"]!="available":
        raise ValueError("History unavailable")
    versions=[r["delivery_id"] for r in history_state["records"] if r["project"]==project]
    if type(delivery_id) is not int or not versions or delivery_id!=max(versions):
        raise ValueError("Latest delivery changed")
    raw=load(root,project,delivery_id)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        previous=strict_json(z.read("manifest.json"))
    current=build_delivery(snapshot,project)
    return {"project":project,"delivery_id":delivery_id,"older_at":previous["generated_at_utc"],
            "current_at":current["generated_at_utc"],"cycle_analysis":compare_cycles(previous,current),
            "saved_archive_reverified":True,"current_artifact_bytes_reverified":False,
            "delivery_authorized":False,"execution_authorized":False}
