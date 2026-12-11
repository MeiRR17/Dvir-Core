"""Explicit GitHub-derived release staging and rollback. No checkout mutation or automatic restart."""
import argparse
import fcntl
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from contextlib import contextmanager
import runtime
import workflow_lifecycle as lifecycle
from commissioning_preflight import assess

ORIGINS={"https://github.com/MeiRR17/Dvir-Core","https://github.com/MeiRR17/Dvir-Core.git",
         "git@github.com:MeiRR17/Dvir-Core.git"}
REF="refs/remotes/origin/feature/agent-gateway-subscription-only"
MAX_RELEASES=5
MAX_BYTES=32*1024*1024
MAX_FILES=500
SHA=re.compile(r"[0-9a-f]{40}")
CHECKOUT=pathlib.Path(__file__).resolve().parent.parent

def digest(data):return hashlib.sha256(data).hexdigest()
def valid_sha(value):
    if not isinstance(value,str) or not SHA.fullmatch(value):raise ValueError("Full commit SHA required")
    return value

def git(repo,*args):
    env={"PATH":os.defpath,"HOME":str(pathlib.Path.home()),"GIT_CONFIG_NOSYSTEM":"1",
         "GIT_CONFIG_GLOBAL":"/dev/null","GIT_OPTIONAL_LOCKS":"0","LC_ALL":"C"}
    return subprocess.run(["/usr/bin/git","-C",str(repo),"-c","core.hooksPath=/dev/null",*args],
                          env=env,check=True,capture_output=True,timeout=30).stdout

def private_dir(path):
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Private directory required")

def release_root(root,create=False):
    private_dir(root)
    target=root/"workflow-releases"
    if create:target.mkdir(mode=0o700,exist_ok=True)
    private_dir(target)
    return target

@contextmanager
def lock(directory):
    fd=os.open(directory/"release.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1:
            raise ValueError("Unsafe release lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:os.close(fd)

def safe_read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as file:
        s=os.fstat(file.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1 or s.st_size>limit:
            raise ValueError("Unsafe release file")
        data=file.read(limit+1)
        if len(data)>limit:raise ValueError("File limit")
        return data

def write_json(path,value):
    fd,tmp=tempfile.mkstemp(prefix=".release-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as file:json.dump(value,file,sort_keys=True);file.flush();os.fsync(file.fileno())
        os.replace(tmp,path)
    finally:
        pathlib.Path(tmp).unlink(missing_ok=True)

def tree_hash(directory):
    private_dir(directory)
    files={}
    size=0
    for base,dirs,names in os.walk(directory,followlinks=False):
        for name in dirs:private_dir(pathlib.Path(base)/name)
        for name in names:
            path=pathlib.Path(base)/name
            rel=path.relative_to(directory).as_posix()
            data=safe_read(path,MAX_BYTES-size)
            size+=len(data)
            files[rel]=digest(data)
            if len(files)>MAX_FILES:raise ValueError("File count limit")
    if not {"workflow_lifecycle.py","commissioning_smoke.py","dashboard.py"}<=files.keys():
        raise ValueError("Missing release entrypoints")
    return digest(json.dumps(files,sort_keys=True,separators=(",",":")).encode())

def verify(directory,commit):
    valid_sha(commit)
    target=directory/commit
    private_dir(target)
    record=json.loads(safe_read(target/"release.json",65536))
    if record["commit"]!=commit or record["smoke_passed"] is not True or record["tree_sha256"]!=tree_hash(target/"gateway"):
        raise ValueError("Release integrity mismatch")
    return target

def stage(root,repo,commit):
    valid_sha(commit)
    if git(repo,"remote","get-url","origin").decode().strip() not in ORIGINS:
        raise ValueError("Unexpected GitHub origin")
    git(repo,"merge-base","--is-ancestor",commit,REF)
    if git(repo,"rev-parse",commit+"^{commit}").decode().strip()!=commit:
        raise ValueError("Commit mismatch")
    # The caller explicitly approves running the selected reviewed commit.
    directory=release_root(root,create=True)
    with lock(directory):
        if (directory/commit).exists():verify(directory,commit);return {"state":"already_staged","commit":commit}
        if sum(bool(SHA.fullmatch(p.name)) for p in directory.iterdir())>=MAX_RELEASES:
            raise ValueError("Release capacity reached")
        raw=git(repo,"archive","--format=tar",commit,"gateway")
        if len(raw)>MAX_BYTES:raise ValueError("Archive limit")
        with tempfile.TemporaryDirectory(dir=directory,prefix=".stage-") as tmp:
            target=pathlib.Path(tmp)
            seen=set()
            with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as archive:
                for member in archive:
                    p=pathlib.PurePosixPath(member.name)
                    if p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0]!="gateway" or member.name in seen:
                        raise ValueError("Unsafe archive path")
                    seen.add(member.name)
                    if len(seen)>MAX_FILES:raise ValueError("Archive member limit")
                    dest=target.joinpath(*p.parts)
                    if member.isdir():dest.mkdir(mode=0o700,parents=True,exist_ok=True);continue
                    if not member.isfile() or member.size>MAX_BYTES:raise ValueError("Unsafe archive member")
                    dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    with archive.extractfile(member) as source,os.fdopen(os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"wb") as out:
                        shutil.copyfileobj(source,out)
            before=tree_hash(target/"gateway")
            with tempfile.TemporaryDirectory(prefix="dvir-release-home-") as home:
                env={"HOME":home,"PATH":os.defpath,"PYTHONDONTWRITEBYTECODE":"1","PYTHONNOUSERSITE":"1"}
                result=subprocess.run([sys.executable,"-B","-s",str(target/"gateway/commissioning_smoke.py")],
                                      cwd=target/"gateway",env=env,capture_output=True,timeout=90,check=True)
            report=json.loads(result.stdout)
            if report["state"]!="synthetic_smoke_passed" or report["provider_calls"] is not False or tree_hash(target/"gateway")!=before:
                raise ValueError("Candidate smoke or integrity check failed")
            write_json(target/"release.json",{"commit":commit,"tree_sha256":before,"smoke_passed":True})
            os.rename(target,directory/commit)
        return {"state":"staged","commit":commit,"smoke_passed":True,"activated":False}

def selection(directory):
    try:data=json.loads(safe_read(directory/"selection.json",4096))
    except FileNotFoundError:return {"active":None,"previous":None}
    for key in ("active","previous"):
        if data[key] is not None:valid_sha(data[key])
    return data

def switch(root,commit=None,rollback=False):
    directory=release_root(root)
    with lock(directory):
        if lifecycle.request(root,"status")["state"]!="not_running":raise ValueError("Stop managed dashboard first")
        state=selection(directory)
        target=state["previous"] if rollback else commit
        verify(directory,target)
        if target!=state["active"]:
            state={"active":target,"previous":state["active"]}
            write_json(directory/"selection.json",state)
        return dict(state,state="selected",server_started=False,data_rollback_performed=False)

def start_selected(root):
    directory=release_root(root)
    with lock(directory):
        if lifecycle.request(root,"status")["state"]!="not_running":raise ValueError("Stop managed dashboard first")
        active=selection(directory)["active"]
        target=verify(directory,active)
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1")
        result=subprocess.run([sys.executable,"-B","-s",str(target/"gateway/workflow_lifecycle.py"),"start"],
                              cwd=target/"gateway",env=env,capture_output=True,timeout=30,check=True)
        return {"state":"start_reported","commit":active,"lifecycle":json.loads(result.stdout)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("stage","select","rollback","status","start-selected"))
    parser.add_argument("commit",nargs="?")
    parser.add_argument("--approved-reviewed-commit",action="store_true")
    args=parser.parse_args()
    try:
        root=runtime.ROOT
        if args.action not in ("stage","select") and args.commit is not None:raise ValueError("Unexpected commit")
        if args.action=="stage":
            if not args.approved_reviewed_commit:raise ValueError("Explicit reviewed-commit approval required")
            if assess()["blocking_checks"]:raise ValueError("Preflight blocked")
            runtime.setup()
            result=stage(root,CHECKOUT,args.commit)
        elif args.action=="select":result=switch(root,args.commit)
        elif args.action=="rollback":result=switch(root,rollback=True)
        elif args.action=="start-selected":result=start_selected(root)
        else:result=selection(release_root(root))
        print(json.dumps(result));return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError,tarfile.TarError):
        print(json.dumps({"state":"rejected","detail":"Check reviewed commit, local Git ref, private release storage, smoke test and managed status."}))
        return 1

if __name__=="__main__":raise SystemExit(main())
