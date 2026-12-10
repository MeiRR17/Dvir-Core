"""Fixed on-demand Dagu health workflow. No schedules or caller commands."""
import argparse,fcntl,json,math,re,os,shlex,shutil,signal,stat,subprocess,tempfile,time,uuid,urllib.request,urllib.error
from pathlib import Path
from service_actions import strict_json
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
KEY="dashboard-health"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise urllib.error.URLError("Redirect refused")
def check():
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with op.open("http://127.0.0.1:8766/api/status",timeout=25) as r:
        raw=r.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError("Response limit")
    d=json.loads(raw)
    if d["schema_version"]!="1.0" or len(d["registry"])!=50 or d["workspace"]["last_exit"]!=0:raise ValueError("Health gate")
    print("Dashboard and workspace verified")
def disk():
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise ValueError("Disk reserve")
    print("Disk reserve verified")
def parse(raw):
    if strict_json(raw)!={"action":"run","workflow":KEY}:raise ValueError("Unsupported workflow")
def read(root):
    p=root/"workflow-audit.json"
    try:fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return []
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>65536:raise ValueError("Invalid audit")
        raw=f.read(65537)
    if len(raw)>65536:raise ValueError("Audit size")
    rows=strict_json(raw)
    if not isinstance(rows,list) or len(rows)>20:raise ValueError("Audit schema")
    for x in rows:
        if not isinstance(x,dict) or x.get("workflow")!=KEY or x.get("status") not in ("running","succeeded","failed","timed-out","interrupted"):raise ValueError("Audit row")
    return rows
def save(root,rows):
    fd,tmp=tempfile.mkstemp(prefix=".workflow-",dir=root)
    try:
        with os.fdopen(fd,"w") as f:json.dump(rows[-20:],f,allow_nan=False)
        os.replace(tmp,root/"workflow-audit.json")
    finally:Path(tmp).unlink(missing_ok=True)
def run_dag(dag,home,runid):
    env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(home),"DAGU_HOME":str(home),"TMPDIR":str(home)}
    # Isolated configuration, process group and bounded lifetime.
    p=subprocess.Popen(["/opt/homebrew/bin/dagu","start","--dagu-home",str(home),"--run-id",runid,str(dag)],
                       cwd=home,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    try:return p.wait(timeout=90)
    except subprocess.TimeoutExpired:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
                p.wait(timeout=5)
        raise
def perform(root=None,runner=run_dag):
    root=ROOT if root is None else root
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(root/"workflow-action.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rows=read(root)
        for old in rows:
            if old["status"]=="running":old["status"]="interrupted"
        runid=uuid.uuid4().hex;start=time.monotonic()
        row={"workflow":KEY,"run_id":runid,"status":"running","started_at":time.time(),"trigger":"manual","scheduled":False}
        rows.append(row);save(root,rows)
        try:
            with tempfile.TemporaryDirectory(prefix="dvir-workflow-",dir="/private/tmp") as tmp:
                path=Path(tmp);dag=path/"health.yaml";worker=Path(__file__).resolve()
                def command(a):return json.dumps(shlex.join(["/usr/bin/python3",str(worker),a]))
                dag.write_text("steps:\n  - name: disk\n    command: "+command("--disk")+"\n  - name: health\n    command: "+command("--check")+"\n    depends:\n      - disk\n")
                code=runner(dag,path,runid)
                row.update(status="succeeded" if code==0 else "failed",exit_code=code)
        except subprocess.TimeoutExpired:row.update(status="timed-out")
        except Exception:row.update(status="failed")
        row.update(finished_at=time.time(),duration_ms=round((time.monotonic()-start)*1000))
        save(root,rows)
        return row
def snapshot():
    try:
        recent=[]
        for row in read(ROOT)[-10:][::-1]:
            item={"workflow":KEY,"status":row["status"],"trigger":"manual","scheduled":False}
            rid=row.get("run_id")
            if isinstance(rid,str) and re.fullmatch(r"[a-f0-9]{32}",rid):item["run_id"]=rid
            for name in ("started_at","finished_at","duration_ms","exit_code"):
                v=row.get(name)
                if type(v) in (int,float) and math.isfinite(v):item[name]=v
            recent.append(item)
        return {"recent":recent,"scheduled":False,"allowed_workflow":KEY}
    except (OSError,ValueError,TypeError):return None
def execute():
    try:
        row=perform()
        return (200 if row["status"]=="succeeded" else 409),{"ok":row["status"]=="succeeded","message":"Workflow "+row["status"],"run":row}
    except BlockingIOError:return 409,{"ok":False,"message":"Workflow already running"}
    except (OSError,ValueError):return 409,{"ok":False,"message":"Workflow unavailable"}
if __name__=="__main__":
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument("--check",action="store_true");g.add_argument("--disk",action="store_true");g.add_argument("--run",action="store_true");a=p.parse_args()
    if a.check:check()
    elif a.disk:disk()
    else:
        r=perform();print(json.dumps(r));raise SystemExit(r["status"]!="succeeded")
