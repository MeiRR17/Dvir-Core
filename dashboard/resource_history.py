"""Bounded real resource snapshots; sampled only when dashboard API is refreshed."""
import json,time,tempfile,os
from pathlib import Path
MAX_SAMPLES=1440
def append(path,sample,now=None):
    now=time.time() if now is None else now
    try:
        data=json.loads(path.read_text())
        if not isinstance(data,list):data=[]
        data=[x for x in data if isinstance(x,dict) and isinstance(x.get("epoch"),(int,float)) and now-86400<=x["epoch"]<=now]
    except (OSError,ValueError):data=[]
    if not data or now-data[-1]["epoch"]>=60:
        data.append({"epoch":now,**sample})
        data=data[-MAX_SAMPLES:]
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".history-",dir=path.parent)
        with os.fdopen(fd,"w") as f:json.dump(data,f)
        os.replace(tmp,path)
    return data
def sample(path,disk,hardware):
    vm=hardware.get("vm") or {}
    raw=hardware.get("cpu_load")
    try:load=float(raw.strip("{} ").split()[0])
    except (AttributeError,ValueError,IndexError):load=None
    return append(path,{"disk_free":disk.free,"wired":vm.get("wired"),"compressed":vm.get("compressed"),"load1":load})
