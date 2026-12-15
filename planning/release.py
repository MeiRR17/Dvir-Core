"""Fixed dashboard release manifest and reversible file transaction.
No service controller invocation, no user data, no changes to Git.
"""
import argparse,fcntl,hashlib,json,os,re,shutil,stat,subprocess,tempfile,time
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
def write(root,rel,data):
    p=scoped(root,rel);p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".release-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data)
        os.replace(tmp,p)
    finally:Path(tmp).unlink(missing_ok=True)
def previous(root,entries):
    result={}
    for key in entries:
        p=scoped(root,key)
        try:result[key]=regular(p)
        except FileNotFoundError:result[key]=None
    return result
def restore(root,before):
    for key,data in before.items():
        if data is not None:write(root,key,data)
        else:scoped(root,key).unlink(missing_ok=True)
    if previous(root,before)!=before:raise RuntimeError("Rollback verification failed")
def transaction(root,entries,verify,backup,recover):
    before=previous(root,entries)
    backup(before)
    try:
        for key,data in entries.items():write(root,key,data)
        if previous(root,entries)!=entries:raise RuntimeError("Release hash mismatch")
        verify()
    except Exception:
        restore(root,before);recover()
        raise
    return before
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
def restart():
    subprocess.run(["/bin/launchctl","kickstart","-k","gui/"+str(os.getuid())+"/com.dvircore.dashboard"],check=True,timeout=15)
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
    p=argparse.ArgumentParser();p.add_argument("action",choices=["rehearse","apply"]);args=p.parse_args()
    if args.action=="apply":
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
                def recover():restart();healthy(before_services)
                def check():
                    recover()
                    subprocess.run(["/opt/homebrew/bin/node",str(REPO/"dashboard-refine/tests/browser.cjs")],cwd=REPO,timeout=180,check=True)
                transaction(RUNTIME,entries,check,backup,recover)
            else:
                if previous(RUNTIME,entries)!=old:raise RuntimeError("Live runtime changed during rehearsal")
                healthy(before_services)
        result={"at":time.time(),"action":args.action,"status":"verified","files":len(entries),"rollback_rehearsal_ms":rehearsal_ms,"rollback_hashes_matched":True,"live_health_verified":True,"legacy_verified":True,"services_unchanged":True,"live_rollback_exercised":False,"commit":subprocess.check_output(["/usr/bin/git","-C",str(REPO),"rev-parse","HEAD"],text=True,timeout=5).strip()}
        record(result);print(json.dumps(result))
if __name__=="__main__":main()
