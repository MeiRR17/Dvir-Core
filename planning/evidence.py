"""Audit accepted-task evidence without mutating roadmap or fetching remotes."""
import json,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
BRANCHES=("feature/macos-maintenance","feature/agent-gateway-subscription-only")
def refs(e):
    single=e.get("commit")
    multiple=e.get("commits",[])
    if not isinstance(multiple,list):raise ValueError("Invalid commit list")
    return ([single] if single is not None else [])+multiple
def check_record(t):
    e=t.get("evidence")
    if not isinstance(e,dict):raise ValueError("Missing evidence: "+t["id"])
    for key in ("tests","limitation"):
        if not isinstance(e.get(key),str) or not e[key].strip():raise ValueError("Missing "+key+": "+t["id"])
    values=refs(e)
    if not values or any(not isinstance(x,str) or not re.fullmatch(r"[0-9a-f]{7,64}",x) for x in values):raise ValueError("Invalid commit references: "+t["id"])
    return values
def audit(data,repo=None,check_commit=None):
    repo=HERE.parent if repo is None else repo
    def reachable(ref):
        cmd=["/usr/bin/git","-C",str(repo)]
        result=subprocess.run(cmd+["rev-parse","--verify",ref+"^{commit}"],capture_output=True,text=True,timeout=5)
        if result.returncode:return False
        full=result.stdout.strip()
        return any(subprocess.run(cmd+["merge-base","--is-ancestor",full,b],capture_output=True,timeout=5).returncode==0 for b in BRANCHES)
    check=reachable if check_commit is None else check_commit
    rows=[]
    for t in data["tasks"]:
        if t["status"]!="accepted":continue
        values=check_record(t)
        if not all(check(v) for v in values):raise ValueError("Unreachable evidence commit: "+t["id"])
        rows.append(t["id"])
    return rows
if __name__=="__main__":
    rows=audit(json.loads((HERE/"backlog.json").read_text()))
    print("Validated evidence for",len(rows),"accepted tasks; commits reachable from local approved branches")
