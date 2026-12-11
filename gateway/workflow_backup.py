"""Owner-local cold backup and isolated recovery of Workflow data (not credentials or agent sessions)."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import stat
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime,timezone
import runtime
import workflow_lifecycle
from delivery_validator import strict_json

DBS={"evidence.sqlite","handoffs.sqlite","remediation.sqlite","delivery-history.sqlite"}
MAX_BYTES=768*1024*1024
MAX_FILES=10000
MAX_META=4*1024*1024
CHUNK=65536
PLAN=re.compile(r"plans/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.json")
ART=re.compile(r"evidence-artifacts/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")

def allowed(name):
    return isinstance(name,str) and len(name)<=1024 and (
        name in DBS or PLAN.fullmatch(name) is not None or
        (ART.fullmatch(name) is not None and not any(p in (".","..") for p in name.split("/"))))

def private_dir(path):
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Private directory required")

def private_file(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    s=os.fstat(fd)
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1:
        os.close(fd)
        raise ValueError("Unsafe source file")
    return os.fdopen(fd,"rb")

def inventory(root):
    private_dir(root)
    result=[]
    for name in sorted(DBS):
        path=root/name
        try:
            with private_file(path):pass
        except FileNotFoundError:continue
        result.append(name)
    for name in ("plans","evidence-artifacts"):
        base=root/name
        try:private_dir(base)
        except FileNotFoundError:continue
        for folder,dirs,files in os.walk(base,followlinks=False):
            for d in dirs:private_dir(pathlib.Path(folder)/d)
            for f in files:
                path=pathlib.Path(folder)/f
                relative=path.relative_to(root).as_posix()
                if name=="plans" and f.endswith(".lock"):continue
                if not allowed(relative):raise ValueError("Unexpected data file")
                with private_file(path):pass
                result.append(relative)
                if len(result)>MAX_FILES:raise ValueError("File limit")
    return sorted(result)

def metadata(root,names):
    result={}
    for name in names:
        with private_file(root/name) as f:
            s=os.fstat(f.fileno())
            result[name]=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    return result

def check_quiet(root):
    if workflow_lifecycle.request(root,"status")["state"]!="not_running":
        raise ValueError("Stop managed dashboard first")
    for name in DBS:
        for suffix in ("-wal","-journal","-shm"):
            if (root/(name+suffix)).exists():raise ValueError("SQLite sidecar present; close writers first")

def create(root,destination):
    """Caller confirms all other writers stopped; managed status is not a global lock."""
    root=pathlib.Path(root)
    destination=pathlib.Path(destination)
    private_dir(destination.parent)
    if destination.resolve().is_relative_to(root.resolve()):raise ValueError("Backup must be outside runtime root")
    check_quiet(root)
    names=inventory(root)
    before=metadata(root,names)
    if sum(s[2] for s in before.values())>MAX_BYTES:raise ValueError("Backup capacity exceeded")
    fd,tmp=tempfile.mkstemp(prefix=".backup-",dir=destination.parent)
    os.close(fd)
    try:
        entries=[]
        total=0
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_STORED) as z:
            for name in names:
                with private_file(root/name) as source,z.open("data/"+name,"w") as out:
                    digest=hashlib.sha256()
                    size=0
                    while block:=source.read(CHUNK):
                        size+=len(block);total+=len(block)
                        if total>MAX_BYTES or size>before[name][2]:raise ValueError("Source changed or size limit")
                        digest.update(block);out.write(block)
                    if size!=before[name][2]:raise ValueError("Source changed")
                entries.append({"name":name,"size":size,"sha256":digest.hexdigest()})
            check_quiet(root)
            if inventory(root)!=names or metadata(root,names)!=before:raise ValueError("Source changed during backup")
            manifest={"schema_version":1,"kind":"workflow_data_backup","created_at_utc":datetime.now(timezone.utc).isoformat(),
                      "entries":entries,"bytes":total,"all_writers_stopped_independently_verified":False,
                      "credentials_included":False,"active_state_modified":False}
            raw=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()
            if len(raw)>MAX_META:raise ValueError("Manifest limit")
            z.writestr("backup-manifest.json",raw)
        with private_file(pathlib.Path(tmp)) as stream:report=validate(stream)
        if report["state"]!="consistent":raise ValueError("Backup verification failed")
        # Exclusive publication; do not replace an existing backup.
        os.link(tmp,destination)
        return report
    finally:pathlib.Path(tmp).unlink(missing_ok=True)

def validate(stream,extract=None):
    """Read ZIP without executing or extracting arbitrary members."""
    stream.seek(0,os.SEEK_END)
    if stream.tell()>MAX_BYTES+16*1024*1024:raise ValueError("Archive limit")
    stream.seek(0)
    with zipfile.ZipFile(stream) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        if len(names)>MAX_FILES+1 or len(set(names))!=len(names) or "backup-manifest.json" not in names:
            raise ValueError("Invalid members")
        for i in infos:
            if i.filename!="backup-manifest.json" and not (i.filename.startswith("data/") and allowed(i.filename[5:])):
                raise ValueError("Unsafe member name")
            if i.is_dir() or stat.S_IFMT(i.external_attr>>16) not in (0,stat.S_IFREG) or i.flag_bits&1 or i.compress_type!=zipfile.ZIP_STORED or i.compress_size!=i.file_size:
                raise ValueError("Unsupported member type")
        if z.getinfo("backup-manifest.json").file_size>MAX_META or sum(i.file_size for i in infos)>MAX_BYTES+MAX_META:raise ValueError("Size limit")
        m=strict_json(z.read("backup-manifest.json"))
        if m["schema_version"]!=1 or m["kind"]!="workflow_data_backup" or m["credentials_included"] is not False:raise ValueError("Invalid manifest")
        entries=m["entries"]
        if not isinstance(entries,list) or len(entries)>MAX_FILES:raise ValueError("Invalid entries")
        expected={"backup-manifest.json"}
        total=0
        for e in entries:
            name=e["name"]
            member="data/"+name
            if not allowed(name) or member in expected or member not in names or type(e["size"]) is not int or e["size"]!=z.getinfo(member).file_size:raise ValueError("Invalid entry")
            expected.add(member)
            total+=e["size"]
            if total>MAX_BYTES:raise ValueError("Size limit")
            digest=hashlib.sha256()
            dest=None
            try:
                if extract is not None:
                    path=extract/name
                    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    dest=os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600),"wb")
                with z.open(member) as source:
                    while block:=source.read(CHUNK):
                        digest.update(block)
                        if dest:dest.write(block)
            finally:
                if dest:dest.close()
            if digest.hexdigest()!=e["sha256"]:raise ValueError("Digest mismatch")
        if expected!=set(names) or total!=m["bytes"]:raise ValueError("Archive manifest mismatch")
        return {"state":"consistent","files":len(entries),"bytes":total,
                "authenticity_verified":False,"active_state_modified":False}

def recover(archive,destination,active_root):
    destination=pathlib.Path(destination)
    private_dir(destination.parent)
    if destination.resolve().is_relative_to(pathlib.Path(active_root).resolve()):raise ValueError("Recovery must be outside active root")
    if destination.exists() or destination.is_symlink():raise ValueError("Destination already exists")
    with tempfile.TemporaryDirectory(prefix=".recover-",dir=destination.parent) as tmp:
        root=pathlib.Path(tmp)
        with private_file(pathlib.Path(archive)) as stream:report=validate(stream,root)
        for name in DBS:
            path=root/name
            if path.exists():
                with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro&immutable=1",uri=True,timeout=2)) as db:
                    if db.execute("PRAGMA quick_check").fetchone()!=("ok",):raise ValueError("Recovered SQLite integrity failure")
        # Destination is created exclusively; recovered files remain isolated.
        destination.mkdir(mode=0o700)
        try:
            for child in root.iterdir():os.rename(child,destination/child.name)
        except OSError:
            raise ValueError("Partial isolated recovery; active data unchanged")
    return dict(report,state="recovered_isolated",sqlite_quick_check=True,activation_authorized=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("create","verify","recover"))
    parser.add_argument("archive",type=pathlib.Path)
    parser.add_argument("--destination",type=pathlib.Path)
    parser.add_argument("--all-writers-stopped",action="store_true")
    args=parser.parse_args()
    try:
        if args.action=="create":
            if not args.all_writers_stopped:raise ValueError("Stop all writers and explicitly confirm")
            result=create(runtime.ROOT,args.archive)
        elif args.action=="recover":
            if args.destination is None:raise ValueError("New isolated destination required")
            result=recover(args.archive,args.destination,runtime.ROOT)
        else:
            with private_file(args.archive) as stream:result=validate(stream)
        print(json.dumps(result));return 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error,zipfile.BadZipFile):
        print(json.dumps({"state":"rejected","active_state_modified":False,"detail":"Check writer shutdown, paths, permissions, limits and archive integrity."}));return 1
if __name__=="__main__":raise SystemExit(main())
