"""Bounded, read-only Git metadata for immediate local Projects children."""
from pathlib import Path
import subprocess,time,json,os,tempfile
CACHE=(0,[])
def inventory(root,limit=60,seconds=5):
    root=Path(root); end=time.monotonic()+seconds; out=[];partial=False
    if not root.is_dir():return {"projects":[],"partial":False,"available":False}
    try:paths=sorted(root.iterdir(),key=lambda p:p.name.casefold())
    except OSError:return {"projects":[],"partial":True,"available":False}
    def git(p,args):
        remain=end-time.monotonic()
        if remain<=0:raise TimeoutError()
        r=subprocess.run(["/usr/bin/git","--no-optional-locks","-C",str(p),*args],capture_output=True,text=True,timeout=min(remain,1.2),env={"PATH":"/usr/bin:/bin","GIT_OPTIONAL_LOCKS":"0"})
        return r.stdout.strip() if r.returncode==0 else None
    for p in paths:
        if time.monotonic()>=end or len(out)>=limit:partial=True;break
        if p.is_symlink() or not p.is_dir() or not (p/".git").exists():continue
        try:
            head=git(p,["rev-parse","--short","HEAD"])
            branch=git(p,["symbolic-ref","--short","-q","HEAD"])
            last=git(p,["log","-1","--format=%cI"])
            changes=git(p,["status","--porcelain","--untracked-files=no"])
            out.append({"name":p.name,"branch":branch or ("detached" if head else None),"head":head,"last_commit":last,
                        "tracked_changes":len(changes.splitlines()) if changes is not None else None})
        except (OSError,subprocess.TimeoutExpired,TimeoutError):partial=True
    return {"projects":out,"partial":partial,"available":True}
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance/project-inventory.json"
def snapshot():
    try:
        d=json.loads(STATE.read_text())
        return d if isinstance(d,dict) else {"projects":[],"partial":True,"available":False}
    except (OSError,ValueError):
        return {"projects":[],"partial":True,"available":False}
def main():
    data=inventory(Path.home()/"Documents/Projects",seconds=20)
    data["at"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
    if not data["available"]:raise SystemExit("Project directory unavailable")
    STATE.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".project-inventory-",dir=STATE.parent)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE)
    print(json.dumps({"projects":len(data["projects"]),"partial":data["partial"],"at":data["at"]}))
if __name__=="__main__":main()
