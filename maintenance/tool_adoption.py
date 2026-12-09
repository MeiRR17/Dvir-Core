"""Local smoke checks for adopted developer tools; no shell or private files."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
BIN=Path("/opt/homebrew/bin")
TOOLS={1:("peekaboo","--version"),8:("tmux","-V"),44:("just","--version"),46:("rg","--version"),47:("fzf","--version"),48:("zoxide","--version")}
def run(args,**kw):
    return subprocess.run([str(x) for x in args],capture_output=True,text=True,timeout=12,**kw)
def smoke(rank,exe):
    if rank==1:
        return "version-only","GUI/MCP permissions not yet verified"
    if rank==8:
        sock="dvir-smoke-"+uuid.uuid4().hex[:12]
        base=[exe,"-L",sock,"-f","/dev/null"]
        try:
            a=run(base+["new-session","-d","-s","smoke","/bin/sleep 30"])
            b=run(base+["has-session","-t","smoke"])
            ok=a.returncode==b.returncode==0
        finally:
            run(base+["kill-server"])
    elif rank==46:
        r=run([exe,"--no-config","needle"],input="other\nneedle\n")
        ok=r.returncode==0 and r.stdout.strip()=="needle"
    elif rank==47:
        env={k:v for k,v in os.environ.items() if not k.startswith("FZF_")}
        r=run([exe,"--filter=needle"],input="other\nneedle\n",env=env)
        ok=r.returncode==0 and r.stdout.strip()=="needle"
    else:
        with tempfile.TemporaryDirectory(prefix="dvir-smoke-") as d:
            p=Path(d)
            if rank==44:
                (p/"justfile").write_text("smoke:\n    @echo dvir-ok\n")
                r=run([exe,"--justfile",p/"justfile","--working-directory",p,"smoke"])
                ok=r.returncode==0 and r.stdout.strip()=="dvir-ok"
            else:
                env={**os.environ,"_ZO_DATA_DIR":d}
                a=run([exe,"add",d],env=env)
                b=run([exe,"query",p.name],env=env)
                ok=a.returncode==b.returncode==0 and b.stdout.strip()==d
    return ("smoke-passed","Isolated functional check") if ok else ("smoke-failed","Functional check failed")
def collect():
    out={}
    for rank,(name,arg) in TOOLS.items():
        exe=BIN/name
        item={"status":"not-detected","version":None,"detail":"Executable not present"}
        if exe.is_file():
            try:
                p=run([exe,arg])
                if p.returncode:
                    item.update(status="probe-failed",detail="Version command failed")
                else:
                    item["version"]=(p.stdout or p.stderr).strip().splitlines()[0][:160]
                    item["status"],item["detail"]=smoke(rank,exe)
            except (OSError,subprocess.TimeoutExpired,IndexError):
                item.update(status="probe-failed",detail="Probe could not complete")
        out[str(rank)]=item
    return {"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":out}
def main():
    r=collect()
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="adoption-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump(r,f,indent=2)
    os.replace(path,ROOT/"tool-adoption.json")
    print(json.dumps(r,indent=2))
if __name__=="__main__":main()

