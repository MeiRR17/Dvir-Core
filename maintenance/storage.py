"""Read-only storage inventory and bounded duplicate analysis for Dvir-Core."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time
import tempfile
from macos import ROOT, audit

HOME=Path.home()
GIB=1024**3
TARGETS={
    "exports":("Music/DvirStudio/Exports","production-review"),
    "deliverables":("Music/DvirStudio/Deliverables","production-review"),
    "music-models":("Music/DvirStudio/13-Models","protected-model"),
    "ollama":(".ollama","protected-model"),
    "huggingface":(".cache/huggingface","protected-model"),
    "uv":(".cache/uv","managed-cache"),
    "taamify":(".cache/taamify","application-review"),
    "whisper":(".cache/whisper","protected-model"),
    "library-caches":("Library/Caches","application-review"),
    "downloads":("Downloads","personal-review"),
    "scratch":("Music/DvirStudio/Scratch","production-review"),
    "studio":("Music/DvirStudio","inventory-only"),
    "projects":("Documents/Projects","inventory-only"),
}
DUP_ROOTS=("exports","deliverables","scratch")
SKIP={".git","node_modules","__pycache__"}
def allowed_root(home, relative):
    """Reject symlink ancestors in the explicitly configured target path."""
    home=Path(home);relative=Path(relative)
    if relative.is_absolute() or ".." in relative.parts:return None
    current=home
    for part in relative.parts:
        current=current/part
        if current.is_symlink():return None
    return current if current.is_dir() else None

def files(root, errors, deadline):
    if root is None or root.is_symlink():return
    try:device=root.stat().st_dev
    except OSError:errors[0]+=1;return
    pending=[root]
    while pending:
        if time.monotonic()>=deadline: return
        current=pending.pop()
        try:
            with os.scandir(current) as entries:
                for e in entries:
                    if time.monotonic()>=deadline: return
                    try:
                        st=e.stat(follow_symlinks=False)
                        if st.st_dev!=device:continue
                        if stat.S_ISDIR(st.st_mode):
                            if e.name not in SKIP: pending.append(Path(e.path))
                        elif stat.S_ISREG(st.st_mode):
                            yield Path(e.path),st
                    except OSError: errors[0]+=1
        except OSError: errors[0]+=1
def inventory(root,deadline):
    errors=[0]; count=logical=allocated=0; seen=set(); groups=collections.Counter(); old=0
    for p,s in files(root,errors,deadline):
        k=(s.st_dev,s.st_ino)
        if k in seen: continue
        seen.add(k); count+=1; logical+=s.st_size; allocated+=s.st_blocks*512
        groups[p.relative_to(root).parts[0]]+=s.st_blocks*512
        if time.time()-s.st_mtime>30*86400: old+=s.st_blocks*512
    return {"files":count,"logical_bytes":logical,"allocated_bytes":allocated,
            "older_than_30d_bytes":old,"errors":errors[0],
            "complete":time.monotonic()<deadline and not errors[0],"excluded_directory_names":sorted(SKIP),
            "largest_children":[{"name":k,"allocated_bytes":v} for k,v in groups.most_common(8)]}
def fingerprint(path,original,full=False,deadline=None):
    # Avoid symlinks, changing files and hard-linked aliases. No file contents are exported.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        def identity(s): return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if identity(os.fstat(f.fileno()))!=identity(original): raise OSError("changed")
        h=hashlib.sha256()
        if full:
            for chunk in iter(lambda:f.read(1024*1024),b""):
                if deadline is not None and time.monotonic()>=deadline:raise TimeoutError("Hash budget exhausted")
                h.update(chunk)
        else:
            h.update(f.read(65536))
            f.seek(max(0,original.st_size-65536));h.update(f.read(65536))
        if identity(os.fstat(f.fileno()))!=identity(original): raise OSError("changed")
        return h.hexdigest()
def duplicates(roots,seconds=35,budget=2*GIB,min_size=1024**2):
    deadline=time.monotonic()+seconds; errors=[0]; groups=collections.defaultdict(list); seen=set()
    for root in roots:
        for p,s in files(root,errors,deadline):
            k=(s.st_dev,s.st_ino)
            if s.st_size<min_size or k in seen or s.st_nlink!=1: continue
            seen.add(k);groups[s.st_size].append((p,s))
    sample=collections.defaultdict(list); used=0; truncated=time.monotonic()>=deadline
    for size,items in sorted(groups.items(),key=lambda pair: pair[0]*(len(pair[1])-1),reverse=True):
        if len(items)<2: continue
        for p,s in items:
            if time.monotonic()>=deadline or used+131072>budget:
                truncated=True;break
            used+=131072
            try: sample[(size,fingerprint(p,s))].append((p,s))
            except OSError: errors[0]+=1
        if truncated: break
    exact=collections.defaultdict(list)
    for (size,_),items in sorted(sample.items(),key=lambda pair: pair[0][0]*(len(pair[1])-1),reverse=True):
        if len(items)<2: continue
        for p,s in items:
            if time.monotonic()>=deadline or used+size>budget:
                truncated=True;break
            used+=size
            try: exact[(size,fingerprint(p,s,True,deadline))].append((p,s))
            except OSError: errors[0]+=1
        if time.monotonic()>=deadline or used>=budget:
            truncated=True;break
    result=[]
    for (size,digest),items in exact.items():
        if len(items)<2: continue
        result.append({"size_bytes":size,"sha256":digest,"paths":[str(p) for p,s in items],
                       "logical_duplicate_bytes":size*(len(items)-1)})
    result.sort(key=lambda r:r["logical_duplicate_bytes"],reverse=True)
    return {"groups":result,"group_count":len(result),"logical_duplicate_bytes":sum(r["logical_duplicate_bytes"] for r in result),
            "read_budget_bytes":budget,"charged_bytes":used,"partial":truncated or bool(errors[0]),"errors":errors[0],
            "note":"Logical duplicate bytes only; APFS clones/shared blocks, active references and actual free-space savings are not determined."}
def report(keys,seconds,dupes,duplicate_budget=2*GIB):
    disk=shutil.disk_usage("/System/Volumes/Data")
    result={"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
            "disk":{"total":disk.total,"used":disk.used,"free":disk.free},"targets":{}}
    for key in keys:
        rel,policy=TARGETS[key];root=allowed_root(HOME,rel)
        if root is not None:
            result["targets"][key]={"path":str(root),"policy":policy,**inventory(root,time.monotonic()+seconds)}
    if dupes:
        result["duplicates"]=duplicates([r for k in DUP_ROOTS if (r:=allowed_root(HOME,TARGETS[k][0])) is not None],seconds=max(10,seconds*4),budget=duplicate_budget)
    return result
def store(result):
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="storage-",suffix=".json",dir=ROOT)
    with os.fdopen(fd,"w") as f: json.dump(result,f,indent=2)
    return path
def summary(r):
    return {"disk":r["disk"],"targets":{k:{x:v[x] for x in ("policy","files","allocated_bytes","complete","errors")} for k,v in r["targets"].items()},
            "duplicates":{k:v for k,v in r.get("duplicates",{}).items() if k!="groups"}}
def main():
    p=argparse.ArgumentParser();p.add_argument("--targets",nargs="+",choices=TARGETS,default=list(TARGETS)[:11]);p.add_argument("--seconds",type=int,default=8);p.add_argument("--duplicates",action="store_true");p.add_argument("--duplicate-budget-gib",type=int,default=2)
    a=p.parse_args()
    if not 1<=a.seconds<=60: p.error("seconds must be 1–60")
    if not 1<=a.duplicate_budget_gib<=16: p.error("duplicate budget must be 1–16 GiB")
    r=report(a.targets,a.seconds,a.duplicates,a.duplicate_budget_gib*GIB);path=store(r);audit("storage:scan",None,True)
    print(json.dumps({**summary(r),"local_report":path},indent=2))
if __name__=="__main__":main()

