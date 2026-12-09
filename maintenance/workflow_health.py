"""Execute a fixed, local, read-only Dagu maintenance workflow on demand."""
import fcntl,json,os,shlex,subprocess,tempfile,time,uuid
from pathlib import Path
from urllib.request import build_opener,ProxyHandler
from macos import ROOT

BASE=Path(__file__).resolve().parent
def check():
    opener=build_opener(ProxyHandler({}))
    with opener.open("http://127.0.0.1:8766/api/status",timeout=25) as r:
        data=json.load(r)
    if len(data.get("registry",[]))!=50:raise RuntimeError("Registry incomplete")
    if data["workspace"]["last_exit"]!=0:raise RuntimeError("Workspace health not confirmed")
    print("Dashboard API and workspace service verified")

def save(record):
    fd,path=tempfile.mkstemp(prefix="workflow-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump(record,f,indent=2)
    os.replace(path,ROOT/"workflow-health.json")

def main():
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (ROOT/"workflow-health.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        runid=uuid.uuid4().hex
        record={"run_id":runid,"name":"Read-only maintenance health","status":"running","at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
        save(record)
        try:
            home=ROOT/"dagu"
            home.mkdir(mode=0o700,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="dvir-health-") as d:
                dag=Path(d)/"dvir-health.yaml"
                scan=shlex.join(["/usr/bin/python3",str(BASE/"storage.py"),"--targets","scratch","exports","deliverables","--seconds","3"])
                verify=shlex.join(["/usr/bin/python3",str(Path(__file__).resolve()),"--check"])
                # JSON string literals are valid YAML scalar strings.
                dag.write_text("steps:\n  - name: inventory\n    command: "+json.dumps(scan)+"\n  - name: verify\n    command: "+json.dumps(verify)+"\n    depends:\n      - inventory\n")
                p=subprocess.run(["/opt/homebrew/bin/dagu","start","--dagu-home",str(home),"--run-id",runid,str(dag)],capture_output=True,text=True,timeout=120)
                record.update(status="succeeded" if p.returncode==0 else "failed",exit_code=p.returncode)
                print(p.stdout[-3500:]);print(p.stderr[-1000:])
        except Exception as e:
            record.update(status="failed",error=type(e).__name__)
        finally:
            record["finished_at"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime());save(record)
        print(json.dumps(record))
        if record["status"]!="succeeded":raise SystemExit(1)
if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--check"]:check()
    elif not sys.argv[1:]:main()
    else:raise SystemExit("Unsupported arguments")
