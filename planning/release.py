"""Fixed dashboard release manifest and reversible file transaction.
No service controller invocation, no user data, no changes to Git.
"""
import argparse,base64,fcntl,hashlib,json,os,plistlib,re,socket,stat,subprocess,sys,tempfile,time,uuid
from contextlib import contextmanager
from pathlib import Path
import urllib.request
import urllib.error
REPO=Path(__file__).resolve().parent.parent
RUNTIME=Path.home()/"Library/Application Support/Dvir-Core/dashboard"
STATE=RUNTIME.parent/"maintenance"
FILES=("server.py","api_contract.py","hardware.py","model_lifecycle.py","knowledge_actions.py","research_import.py","workflow_actions.py","gateway_status.py","plan_overview.py","project_inventory.py","resource_history.py","resource_incidents.py","service_actions.py","service_diagnostics.py","cleanup_review.py","index.html","app.js","registry.json","tabler.min.css","TABLER-LICENSE")
MAX_BYTES=20*1024*1024
ASSET=re.compile(r"/refine/assets/([A-Za-z0-9_.-]+\.(?:js|css))")
def regular(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_size>MAX_BYTES:raise ValueError("Unsafe release file")
        data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError("Release file exceeds limit")
    return data
def sha(data):return hashlib.sha256(data).hexdigest()
def scoped(root,rel):
    path=root
    if root.is_symlink():raise ValueError("Symlink root")
    for part in Path(rel).parts:
        if part in ("..","/"):raise ValueError("Unsafe relative path")
        path=path/part
        if path.is_symlink():raise ValueError("Symlink release path")
    return path
def manifest(repo):
    entries={name:repo/"dashboard"/name for name in FILES}
    entries["roadmap.json"]=repo/"planning/backlog.json"
    entries["pdf_extract.py"]=repo/"integrations/knowledge/pdf_extract.py"
    for name in ("control.py","catalog.json"):entries["service-controller/"+name]=repo/"integrations/services"/name
    dist=repo/"dashboard-refine/dist"
    entries["refine/index.html"]=dist/"index.html"
    for name in ("manifest.webmanifest","sw.js","icon.svg","icon-192.png","icon-512.png","version.json"):
        entries["refine/"+name]=dist/name
    html=regular(entries["refine/index.html"]).decode()
    assets=sorted(set(ASSET.findall(html)))
    if not assets or not any(n.endswith(".js") for n in assets):raise ValueError("Missing built assets")
    for name in assets:entries["refine/assets/"+name]=dist/"assets"/name
    data={k:regular(v) for k,v in entries.items()}
    for key,value in data.items():
        if key.endswith(".py"):compile(value,key,"exec")
        elif key.endswith(".json"):json.loads(value)
    # Entry switches last; referenced hashed assets first.
    return dict(sorted(data.items(),key=lambda x:(0 if x[0].startswith("refine/assets/") else 2 if x[0]=="refine/index.html" else 1,x[0])))
JOURNAL=".release-journal.json"
GUARD=".release-guard.lock"
MAX_JOURNAL=256*1024*1024

def checkpoint(point):
    """No-op production hook; subprocess tests inject abrupt exit here."""

def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def ensure_dirs(root,parent):
    if not root.is_dir() or root.is_symlink():raise ValueError("Invalid release root")
    for part in parent.relative_to(root).parts:
        child=root/part
        if not child.exists():
            child.mkdir(mode=0o700)
            sync_dir(root)
        if child.is_symlink() or not child.is_dir():raise ValueError("Invalid release directory")
        root=child

def atomic_bytes(root,rel,data):
    p=scoped(root,rel)
    ensure_dirs(root,p.parent)
    fd,tmp=tempfile.mkstemp(prefix=".release-tmp-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        checkpoint("file-fsync:"+rel)
        os.replace(tmp,p)
        checkpoint("replace:"+rel)
        sync_dir(p.parent)
        checkpoint("dir-fsync:"+rel)
    finally:Path(tmp).unlink(missing_ok=True)

def write(root,rel,data):
    atomic_bytes(root,rel,data)

def previous(root,entries):
    result={}
    for key in entries:
        p=scoped(root,key)
        try:result[key]=regular(p)
        except FileNotFoundError:result[key]=None
    return result

def validate_key(key):
    if not isinstance(key,str) or not key or Path(key).is_absolute() or any(
            p in ("",".","..") or p.startswith(".release-") for p in key.split("/")):
        raise ValueError("Invalid journal member")

@contextmanager
def guard(root):
    if root.is_symlink() or not root.is_dir():raise ValueError("Invalid release root")
    fd=os.open(root/GUARD,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("Unsafe release guard")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield fd
    finally:os.close(fd)

def journal(root,target):
    if (root/JOURNAL).exists() or (root/JOURNAL).is_symlink():
        raise RuntimeError("Pending release recovery required")
    records={}
    for key,data in target.items():
        validate_key(key)
        scoped(root,key)
        if data is not None and (not isinstance(data,bytes) or len(data)>MAX_BYTES):
            raise ValueError("Invalid release bytes")
        records[key]=None if data is None else {
            "sha256":sha(data),"base64":base64.b64encode(data).decode("ascii")}
    raw=json.dumps({"schema":1,"preimage":records},sort_keys=True,separators=(",",":")).encode()
    if len(raw)>MAX_JOURNAL:raise ValueError("Release journal too large")
    atomic_bytes(root,JOURNAL,raw)
    checkpoint("journal-ready")

def read_journal(root):
    p=root/JOURNAL
    try:fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return None
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_JOURNAL:
            raise ValueError("Unsafe release journal")
        raw=f.read(MAX_JOURNAL+1)
    if len(raw)>MAX_JOURNAL:raise ValueError("Release journal too large")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={"schema","preimage"} or obj["schema"]!=1 or not isinstance(obj["preimage"],dict):
        raise ValueError("Invalid release journal")
    result={}
    for key,record in obj["preimage"].items():
        validate_key(key);scoped(root,key)
        if record is None:result[key]=None;continue
        if not isinstance(record,dict) or set(record)!={"sha256","base64"}:raise ValueError("Invalid preimage")
        data=base64.b64decode(record["base64"],validate=True)
        if len(data)>MAX_BYTES or sha(data)!=record["sha256"]:raise ValueError("Corrupt preimage")
        result[key]=data
    return result

def clear_journal(root):
    (root/JOURNAL).unlink()
    checkpoint("journal-unlink")
    sync_dir(root)
    checkpoint("journal-cleared")

def restore(root,before):
    for key,data in before.items():
        if data is not None:write(root,key,data)
        else:
            path=scoped(root,key)
            try:path.unlink()
            except FileNotFoundError:pass
            # Repeat the directory flush even after an interrupted unlink.
            if path.parent.is_dir():sync_dir(path.parent)
            checkpoint("delete:"+key)
    if previous(root,before)!=before:raise RuntimeError("Rollback verification failed")

def recover_locked(root):
    target=read_journal(root)
    if target is None:return False
    restore(root,target)
    clear_journal(root)
    return True

def recover_pending(root):
    with guard(root):return recover_locked(root)

def transaction(root,entries,verify,backup,recover):
    with guard(root):
        recover_locked(root)
        for key in entries:validate_key(key)
        before=previous(root,entries)
        backup(before)
        journal(root,before)
        try:
            for key,data in entries.items():write(root,key,data)
            if previous(root,entries)!=entries:raise RuntimeError("Release hash mismatch")
            verify()
        except Exception:
            recover_locked(root)
            recover()
            raise
        clear_journal(root)
        return before

def rollback_to(root,target):
    """A durable rollback intent: recovery always finishes the requested old release."""
    with guard(root):
        recover_locked(root)
        journal(root,target)
        recover_locked(root)

def serve(root):
    # Stable launcher outside the mutable release. Keep the exclusive guard
    # inherited across exec for the full server lifetime; no imports before recovery.
    with guard(root) as fd:
        recover_locked(root)
        os.set_inheritable(fd,True)
        # Never read stale timestamp-based bytecode from the previous release.
        cache=root/(".release-pycache-"+uuid.uuid4().hex)
        os.execv(sys.executable,[sys.executable,"-B","-X","pycache_prefix="+str(cache),str(root/"server.py")])

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise urllib.error.URLError('Unexpected redirect')
def http():
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def get(path):
        with op.open("http://127.0.0.1:8766"+path,timeout=30) as r:return r.read(MAX_BYTES+1)
    d=json.loads(get("/api/status"))
    if d["schema_version"]!="1.0" or d["workspace"]["last_exit"]!=0:raise ValueError("Health gate failed")
    if b"<html" not in get("/legacy/").lower():raise ValueError("Legacy fallback unavailable")
    html=get("/refine/").decode()
    assets=set(ASSET.findall(html))
    if not assets:raise ValueError("Refine entry unavailable")
    for name in assets:
        if not get("/refine/assets/"+name):raise ValueError("Asset unavailable")
    return {s["key"]:s["status"] for s in d["local_services"]}
LABEL="com.dvircore.dashboard"
DOMAIN="gui/"+str(os.getuid())
PLIST=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
LAUNCHER=STATE/"release-launcher.py"
def require_guarded_launcher():
    # Migration is a separate A0-approved maintenance action. Never silently
    # change the existing LaunchAgent or run an old direct server in place.
    if regular(LAUNCHER)!=regular(Path(__file__).resolve()):
        raise RuntimeError("Stable release launcher version mismatch")
    cfg=plistlib.loads(regular(PLIST))
    if cfg.get("ProgramArguments")!=["/usr/bin/python3",str(LAUNCHER),"serve"] or cfg.get("Label")!=LABEL:
        raise RuntimeError("Guarded LaunchAgent migration required")
    # A running legacy direct server does not hold the guard: refuse before stop.
    try:
        with guard(RUNTIME):pass
    except BlockingIOError:pass
    else:raise RuntimeError("Running dashboard guard not verified")
def stop_dashboard():
    subprocess.run(["/bin/launchctl","bootout",DOMAIN+"/"+LABEL],check=True,timeout=15)
    # The launcher lock must be free before any mutation. A still-running
    # guarded server causes a hard failure rather than an unsafe update.
    with guard(RUNTIME):
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1",8766))==0:
                raise RuntimeError("Dashboard port still occupied; refusing release")
def start_dashboard():
    subprocess.run(["/bin/launchctl","bootstrap",DOMAIN,str(PLIST)],check=True,timeout=15)
def healthy(expected):
    last=None
    for _ in range(3):
        try:
            current=http()
            if current!=expected:raise ValueError("Service state changed")
            return
        except (OSError,ValueError,KeyError) as e:last=e;time.sleep(1)
    raise RuntimeError("Dashboard verification failed") from last
def record(data):
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    write(STATE,"release-evidence.json",json.dumps(data,allow_nan=False).encode())
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["rehearse","apply","recover","serve"]);args=p.parse_args()
    if args.action=="serve":serve(RUNTIME);return
    if args.action=="recover":recover_pending(RUNTIME);return
    if args.action=="apply":
        require_guarded_launcher()
        from validate import validate
        from evidence import audit as audit_evidence
        from shared_parity import audit as audit_parity
        plan=json.loads((REPO/"planning/backlog.json").read_text())
        validate(plan);audit_evidence(plan);audit_parity()
    entries=manifest(REPO)
    if not (RUNTIME/"server.py").is_file():raise SystemExit("Existing runtime required")
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(STATE/"release.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid release lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        old=previous(RUNTIME,entries)
        before_services=http()
        start=time.monotonic()
        with tempfile.TemporaryDirectory(prefix="dvir-release-",dir=STATE) as tmp:
            stage=Path(tmp)/"stage";stage.mkdir(mode=0o700)
            for key,data in old.items():
                if data is not None:write(stage,key,data)
            def injected_failure():raise RuntimeError("injected readiness failure")
            try:transaction(stage,entries,injected_failure,lambda x:None,lambda:None)
            except RuntimeError as e:
                if str(e)!="injected readiness failure":raise
            else:raise AssertionError("Failure was not injected")
            if previous(stage,entries)!=old:raise AssertionError("Rollback mismatch")
            rehearsal_ms=round((time.monotonic()-start)*1000)
            if args.action=="apply":
                # Persist a fixed-file backup before any runtime mutation; no data/config volumes.
                backup_dir=STATE/"release-backups"/(time.strftime("%Y%m%dT%H%M%S",time.gmtime())+"-"+str(os.getpid()))
                backup_dir.mkdir(mode=0o700,parents=True,exist_ok=False)
                def backup(prior):
                    for key,data in prior.items():
                        if data is not None:write(backup_dir,key,data)
                    write(backup_dir,"manifest.json",json.dumps({k:sha(v) if v is not None else None for k,v in prior.items()}).encode())
                # Quiesce the dashboard before acquiring the runtime guard.
                # A crash leaves it stopped or starting via the guarded launcher.
                stop_dashboard()
                try:
                    transaction(RUNTIME,entries,lambda:None,backup,lambda:None)
                except Exception:
                    # A corrupt/unrecoverable journal must prevent startup.
                    recover_pending(RUNTIME)
                    start_dashboard();healthy(before_services)
                    raise
                try:
                    start_dashboard();healthy(before_services)
                    subprocess.run(["/opt/homebrew/bin/node",str(REPO/"dashboard-refine/tests/browser.cjs")],cwd=REPO,timeout=180,check=True)
                except Exception:
                    stop_dashboard()
                    rollback_to(RUNTIME,old)
                    start_dashboard();healthy(before_services)
                    raise
            else:
                if previous(RUNTIME,entries)!=old:raise RuntimeError("Live runtime changed during rehearsal")
                healthy(before_services)
        result={"at":time.time(),"action":args.action,"status":"verified","files":len(entries),"rollback_rehearsal_ms":rehearsal_ms,"rollback_hashes_matched":True,"live_health_verified":True,"legacy_verified":True,"services_unchanged":True,"live_rollback_exercised":False,"commit":subprocess.check_output(["/usr/bin/git","-C",str(REPO),"rev-parse","HEAD"],text=True,timeout=5).strip()}
        record(result);print(json.dumps(result))
if __name__=="__main__":main()
