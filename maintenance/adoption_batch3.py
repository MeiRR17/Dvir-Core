"""Read-only version and isolated functional evidence for third adoption batch."""
import json,os,plistlib,subprocess,tempfile,time
from pathlib import Path
from adoption_batch2 import ROOT,BIN,run

def version(exe,arg):
    p=run([exe,arg]);return p.returncode,(p.stdout or p.stderr).splitlines()[0][:160]
def cli(exe,arg,detail):
    try:
        rc,v=version(exe,arg)
        return {"status":"version-verified" if rc==0 else "probe-failed","version":v,"detail":detail}
    except Exception as e:return {"status":"probe-failed","detail":type(e).__name__}
def app(name):
    try:
        path=Path("/Applications")/(name+".app")
        with (path/"Contents/Info.plist").open("rb") as f:meta=plistlib.load(f)
        p=run(["/usr/bin/codesign","--verify","--deep","--strict",path])
        return {"status":"signature-verified" if p.returncode==0 else "probe-failed","version":meta.get("CFBundleShortVersionString"),"detail":"Installed; not automatically launched"}
    except Exception as e:return {"status":"probe-failed","detail":type(e).__name__}
def git_worktree():
    with tempfile.TemporaryDirectory(prefix="dvir-worktree-") as d:
        root=Path(d)/"repo";child=Path(d)/"isolated"
        commands=[["init","-q",str(root)],["-C",str(root),"-c","user.name=Dvir Test","-c","user.email=test@example.invalid","-c","commit.gpgsign=false","commit","--allow-empty","-qm","fixture"],["-C",str(root),"worktree","add","-q","--detach",str(child)],["-C",str(root),"worktree","remove",str(child)]]
        for args in commands:
            if run([BIN/"git",*args]).returncode!=0:return {"status":"probe-failed","detail":"Isolated worktree fixture failed"}
        return {"status":"smoke-passed","version":version(BIN/"git","--version")[1],"detail":"Created and removed isolated test worktree"}
def main():
    result={}
    for rank,exe,arg in [(11,"agent-deck","--version"),(19,"claude-squad","version"),(41,"syncthing","--version"),(49,"gitleaks","version"),(40,"ollama","--version"),(34,"whisper-cli","--help")]:
        result[str(rank)]=cli(BIN/exe,arg,"Local CLI present; no new background services or sync folders activated")
    for rank,name in [(18,"SwiftBar"),(21,"Espanso"),(24,"DockDoor"),(25,"Karabiner-Elements"),(31,"Zotero")]:
        result[str(rank)]=app(name)
    try:result["5"]=git_worktree()
    except Exception as e:result["5"]={"status":"probe-failed","detail":type(e).__name__}
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="batch3-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":result},f)
    os.replace(path,ROOT/"batch3-adoption.json")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()
