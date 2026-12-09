"""Verify shared source against the approved local Gateway branch; never fetch."""
import hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
BRANCH="feature/agent-gateway-subscription-only"
FILES=("shared/dvir_productivity.py","shared/README.md")
def compare(local,remote):
    hashes={}
    for name in FILES:
        if local(name)!=remote(name):raise ValueError("Shared contract drift: "+name)
        hashes[name]=hashlib.sha256(local(name)).hexdigest()
    return hashes
def audit(root=ROOT):
    cmd=["/usr/bin/git","-C",str(root)]
    revision=subprocess.check_output(cmd+["rev-parse","--verify",BRANCH+"^{commit}"],text=True,timeout=5).strip()
    hashes=compare(lambda name:(root/name).read_bytes(),
                   lambda name:subprocess.check_output(cmd+["show",revision+":"+name],timeout=5))
    return {"gateway_revision":revision,"shared_sha256":hashes,"status":"matched"}
if __name__=="__main__":print(json.dumps(audit()))
