"""Bounded encrypted backup/restore rehearsal of selected committed planning files.
Temporary repository on the same machine only; not a disaster-recovery backup.
"""
import hashlib,json,os,secrets,subprocess,tempfile,time
from pathlib import Path
from macos import ROOT
FILES=("planning/backlog.json","planning/API_CONTRACT.md","planning/INTEGRATION_PROTOCOL.md")
REPO=Path(__file__).resolve().parent.parent
RESTIC="/opt/homebrew/bin/restic"
def run(args,env=None,cwd=None):
    return subprocess.run(args,check=True,capture_output=True,timeout=60,env=env,cwd=cwd).stdout
def rehearse():
    start=time.monotonic()
    commit=run(["/usr/bin/git","-C",str(REPO),"rev-parse","HEAD"]).decode().strip()
    with tempfile.TemporaryDirectory(prefix="dvir-backup-rehearsal-") as d:
        root=Path(d);source=root/"source";source.mkdir();restored=root/"restore";restored.mkdir()
        expected={}
        for name in FILES:
            data=run(["/usr/bin/git","-C",str(REPO),"show",commit+":"+name])
            if not 0<len(data)<=1024*1024:raise ValueError("Invalid fixture size")
            p=source/Path(name).name;p.write_bytes(data);expected[p.name]=hashlib.sha256(data).hexdigest()
        env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(root),"RESTIC_REPOSITORY":str(root/"repository"),
             "RESTIC_PASSWORD":secrets.token_urlsafe(48),"RESTIC_CACHE_DIR":str(root/"cache")}
        run([RESTIC,"init"],env)
        run([RESTIC,"backup",".","--tag","dvir-rehearsal"],env,source)
        run([RESTIC,"check","--read-data"],env)
        run([RESTIC,"restore","latest","--target",str(restored)],env)
        actual={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in restored.rglob("*") if p.is_file()}
        if actual!=expected:raise ValueError("Restore mismatch")
        return {"status":"verified","at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"commit":commit,
                "files":len(expected),"bytes":sum(p.stat().st_size for p in source.iterdir()),"elapsed_ms":round((time.monotonic()-start)*1000),
                "destination":"temporary same-device rehearsal","production_backup":False,"external_destination_verified":False}
def main():
    data=rehearse()
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".backup-rehearsal-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,ROOT/"backup-rehearsal.json")
    print(json.dumps(data))
if __name__=="__main__":main()
