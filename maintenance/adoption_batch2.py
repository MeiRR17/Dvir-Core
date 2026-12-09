"""Verify installed batch-two tools without starting persistent services."""
import json,os,plistlib,subprocess,tempfile,time
from pathlib import Path
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
BIN=Path("/opt/homebrew/bin")
FORMULAS={14:("dagu","version"),42:("restic","version"),43:("mise","--version"),45:("direnv","version")}
APPS={2:"Hammerspoon",12:"CodexBar",22:"Maccy",23:"AltTab",26:"Stats",28:"LocalSend",29:"MonitorControl"}
def run(args,**kw):
    return subprocess.run([str(x) for x in args],capture_output=True,text=True,timeout=15,**kw)
def main():
    results={}
    for rank,(name,arg) in FORMULAS.items():
        try:
            env={**os.environ,"MISE_OFFLINE":"1","MISE_CHECK_FOR_UPDATES":"0"}
            p=run([BIN/name,arg],env=env)
            results[str(rank)]={"status":"version-verified" if p.returncode==0 else "probe-failed","version":(p.stdout or p.stderr).splitlines()[0][:160],"detail":"Installed; persistent service and shell hooks not enabled"}
        except Exception as e:results[str(rank)]={"status":"probe-failed","detail":type(e).__name__}
    for rank,name in APPS.items():
        try:
            app=Path("/Applications")/(name+".app")
            with (app/"Contents/Info.plist").open("rb") as f:meta=plistlib.load(f)
            p=run(["/usr/bin/codesign","--verify","--deep","--strict",app])
            results[str(rank)]={"status":"signature-verified" if p.returncode==0 else "probe-failed","version":meta.get("CFBundleShortVersionString"),"detail":"Installed; not automatically launched or granted additional permissions"}
        except Exception as e:results[str(rank)]={"status":"probe-failed","detail":type(e).__name__}
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="batch2-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":results},f)
    os.replace(path,ROOT/"batch2-adoption.json")
    print(json.dumps(results,indent=2))
if __name__=="__main__":main()
