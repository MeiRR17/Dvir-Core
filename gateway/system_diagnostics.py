"""On-demand, read-only maintenance observations. Never invokes providers or modifies state."""
import os
import pathlib
import re
import stat
import shutil
from datetime import datetime,timezone
from commissioning_preflight import assess
from delivery_validator import strict_json

DBS=("evidence.sqlite","handoffs.sqlite","remediation.sqlite","delivery-history.sqlite")
SHA=re.compile(r"[0-9a-f]{40}")

def private_dir(path):
    s=path.lstat()
    return stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077

def observe_file(path):
    try:
        s=path.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1:
            return {"state":"unsafe","bytes":None}
        return {"state":"present","bytes":s.st_size}
    except FileNotFoundError:return {"state":"not_initialized","bytes":None}
    except OSError:return {"state":"unavailable","bytes":None}

def release_selection(root,code_directory):
    result={"state":"not_initialized","selected":None,"previous":None,"loaded_candidate":None,
            "tree_integrity_rechecked":False}
    try:
        directory=root/"workflow-releases"
        if not private_dir(directory):raise ValueError("Unsafe release directory")
        actual=pathlib.Path(code_directory).resolve()
        if actual.parent.parent==directory.resolve() and actual.name=="gateway" and SHA.fullmatch(actual.parent.name):
            result["loaded_candidate"]=actual.parent.name
        fd=os.open(directory/"selection.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_nlink!=1 or s.st_size>4096:
                raise ValueError("Unsafe selection")
            data=strict_json(f.read(4097))
        if set(data)!={"active","previous"} or any(v is not None and (not isinstance(v,str) or not SHA.fullmatch(v)) for v in data.values()):
            raise ValueError("Invalid selection")
        result.update(state="recorded",selected=data["active"],previous=data["previous"])
    except FileNotFoundError:pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError):result["state"]="unavailable"
    return result

def diagnostics(root,code_directory):
    root=pathlib.Path(root)
    preflight=assess(root)
    storage={"state":"unavailable","free_bytes":None,"total_bytes":None}
    ledgers=[]
    release={"state":"unavailable","selected":None,"previous":None,"loaded_candidate":None,"tree_integrity_rechecked":False}
    try:
        if not private_dir(root):raise ValueError("Unsafe state root")
        usage=shutil.disk_usage(root)
        storage={"state":"observed","free_bytes":usage.free,"total_bytes":usage.total}
        ledgers=[{"name":name,**observe_file(root/name),"sqlite_integrity_checked":False} for name in DBS]
        release=release_selection(root,code_directory)
    except (OSError,ValueError):pass
    return {"schema_version":1,"checked_at_utc":datetime.now(timezone.utc).isoformat(),
            "preflight":preflight,"storage":storage,"ledgers":ledgers,"release":release,
            "server_response_observed":True,"backup":{"state":"not_recorded","verified":False},
            "production_ready":False,"provider_calls":False,"state_modified":False,
            "limitations":["File metadata only; no database scan or backup search.",
                           "Selection is not proof of loaded code or code integrity.",
                           "No owner Mac commissioning or provider authentication."]}
