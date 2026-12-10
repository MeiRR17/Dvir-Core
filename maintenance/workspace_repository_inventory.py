#!/usr/bin/env python3
"""Collect GitHub repository identities from local project checkouts, no remote requests."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from collections import defaultdict

REMOTE=re.compile(r"(?:https://github\.com/|git@github\.com:)([A-Za-z0-9-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\Z")
def collect(root):
    repos=defaultdict(set)
    for d in sorted(root.iterdir()):
        if d.is_symlink() or not d.is_dir() or not (d/".git").exists():
            continue
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        p=subprocess.run(["/usr/bin/git","-C",str(d),"remote","get-url","origin"],capture_output=True,text=True,timeout=4,env=env)
        m=REMOTE.fullmatch(p.stdout.strip()) if p.returncode==0 else None
        if m:
            repo=m.group(1)
            if repo.split("/")[1] not in (".",".."):
                repos[repo.lower()].add(d.name)
    return [{"repository":r,"checkoutNames":sorted(names)} for r,names in sorted(repos.items())]

def main():
    import time
    root=Path.home()/".local/share/dvir-workspaces"
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.is_symlink() or root.stat().st_uid!=os.getuid():
        raise RuntimeError("unsafe registry directory")
    root.chmod(0o700)
    rows=collect(Path.home()/"Documents/Projects")
    fd,tmp=tempfile.mkstemp(prefix=".repos-",dir=root)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"version":1,"observedAt":int(time.time()),"repositories":rows},f)
        os.replace(tmp,root/"repositories.json")
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    print("REPOSITORIES",len(rows),"CHECKOUTS",sum(len(r["checkoutNames"]) for r in rows))
if __name__=="__main__":
    main()
