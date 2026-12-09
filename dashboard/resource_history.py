"""Bounded resource history; single periodic writer, dashboard reads only."""
import json,time,tempfile,os,math,fcntl
from pathlib import Path
MAX_SAMPLES=1440
MAX_BYTES=2*1024*1024

def read(path,now=None):
    now=time.time() if now is None else now
    try:
        if path.is_symlink() or path.stat().st_size>MAX_BYTES:return []
        data=json.loads(path.read_text())
        if not isinstance(data,list):return []
        return sorted([x for x in data if isinstance(x,dict) and type(x.get("epoch")) in (int,float) and now-86400<=x["epoch"]<=now],key=lambda x:x["epoch"])[-MAX_SAMPLES:]
    except (OSError,ValueError,TypeError):return []

def append(path,sample,now=None):
    now=time.time() if now is None else now
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (path.parent/".resource-history.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        data=read(path,now)
        # 60 s nominal interval; allow 5 s launchd scheduling jitter.
        if not data or now-data[-1]["epoch"]>=55:
            data.append({**sample,"epoch":now})
            data=data[-MAX_SAMPLES:]
            fd,tmp=tempfile.mkstemp(prefix=".history-",dir=path.parent)
            with os.fdopen(fd,"w") as f:json.dump(data,f,allow_nan=False)
            os.replace(tmp,path)
        return data
