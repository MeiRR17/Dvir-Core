"""Local workstream reservations only. No agent launch, checkout, or execution grant."""
import argparse,fcntl,json,os,re,stat,subprocess,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
ENV={"PATH":"/usr/bin:/bin","GIT_OPTIONAL_LOCKS":"0","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
def git(path,*args):
    p=subprocess.run(["/usr/bin/git","--no-optional-locks","-c","core.fsmonitor=false","-c","core.hooksPath=/dev/null","-C",str(path),*args],env=ENV,capture_output=True,text=True,timeout=4,check=True)
    return p.stdout.strip()
def branch_for(owner):
    if not re.fullmatch(r"A[0-9]",owner):raise ValueError("Unknown workstream")
    return "feature/macos-maintenance" if owner=="A0" else "workstream/dvir-core-"+owner.lower()
def verify_checkout(repo,worktrees,owner):
    path=repo if owner=="A0" else worktrees/owner.lower()
    for p in (repo,worktrees,path):
        if p.is_symlink():raise ValueError("Symlink checkout root")
    if not path.is_dir() or not repo.is_dir():raise ValueError("Checkout missing")
    if Path(git(path,"rev-parse","--show-toplevel")).resolve()!=path.resolve():raise ValueError("Checkout root mismatch")
    if (path/git(path,"rev-parse","--git-common-dir")).resolve()!=(repo/git(repo,"rev-parse","--git-common-dir")).resolve():raise ValueError("Repository mismatch")
    try:branch=git(path,"symbolic-ref","--short","HEAD")
    except subprocess.SubprocessError:raise ValueError("Branch unavailable or detached")
    if branch!=branch_for(owner):raise ValueError("Branch mismatch")
    head=git(path,"rev-parse","HEAD")
    if not re.fullmatch(r"[0-9a-f]{40,64}",head):raise ValueError("Invalid HEAD")
    return {"workstream":owner,"branch":branch,"head":head}
def eligible(plan,task_id,owner):
    branch_for(owner)
    tasks={t["id"]:t for t in plan["tasks"]}
    t=tasks.get(task_id)
    if not t or t["workstream"]!=owner:raise ValueError("Task ownership mismatch")
    if t["status"] not in ("planned","partial"):raise ValueError("Task is not assignable")
    if any(tasks[x]["status"]!="accepted" for x in t["depends_on"]):raise ValueError("Dependency not accepted")
    return t
def read_state(root):
    path=root/"assignments.json"
    try:fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return {}
    with os.fdopen(fd,"r") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>65536:raise ValueError("Invalid assignment record")
        data=json.load(f)
    if not isinstance(data,dict):raise ValueError("Invalid ledger")
    for k,v in data.items():
        if not isinstance(v,dict) or not re.fullmatch(r"A[0-9]-[0-9]{2}",k) or v.get("task_id")!=k or v.get("workstream")!=k.split("-")[0] or v.get("branch")!=branch_for(v["workstream"]) or v.get("execution_authorized") is not False:raise ValueError("Invalid reservation")
    if len({v["workstream"] for v in data.values()})!=len(data):raise ValueError("Conflicting reservations")
    return data
def save(root,name,data):
    fd,tmp=tempfile.mkstemp(prefix=".assignment-",dir=root)
    try:
        with os.fdopen(fd,"w") as f:json.dump(data,f,allow_nan=False)
        os.replace(tmp,root/name)
    finally:Path(tmp).unlink(missing_ok=True)
def reserve(plan,repo,worktrees,root,task_id,owner,expected_head):
    eligible(plan,task_id,owner)
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(root/"assignment.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX)
        data=read_state(root)
        observed=verify_checkout(repo,worktrees,owner)
        if observed["head"]!=expected_head:raise ValueError("Checkout HEAD changed")
        if task_id in data or any(v["workstream"]==owner for v in data.values()):raise ValueError("Reservation conflict")
        row={**observed,"task_id":task_id,"reserved_at":time.time(),"execution_authorized":False,"agent_launched":False}
        data[task_id]=row;save(root,"assignments.json",data)
        return row
def release(root,task_id,owner,expected_head):
    branch_for(owner)
    fd=os.open(root/"assignment.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX)
        data=read_state(root);row=data.get(task_id)
        if not row or row["workstream"]!=owner or row["head"]!=expected_head:raise ValueError("Reservation identity mismatch")
        del data[task_id];save(root,"assignments.json",data)
        return {"task_id":task_id,"released":True,"execution_authorized":False}
def preview(plan,repo,worktrees,root):
    data=read_state(root);rows=[]
    for group in plan["workstreams"]:
        owner=group["id"];tasks=[]
        for t in plan["tasks"]:
            if t["workstream"]!=owner:continue
            try:eligible(plan,t["id"],owner);tasks.append(t["id"])
            except ValueError:pass
        try:
            observed=verify_checkout(repo,worktrees,owner);verified=True
        except (OSError,ValueError,subprocess.SubprocessError):
            observed={"workstream":owner,"branch":branch_for(owner),"head":None};verified=False
        reserved=[v["task_id"] for v in data.values() if v["workstream"]==owner]
        rows.append({**observed,"verified":verified,"dependency_ready":tasks if verified else [],"reserved":reserved,
                     "reservation_available":verified and not reserved,"execution_authorized":False})
    return {"at":time.time(),"workstreams":rows,"reservations":len(data),"agent_launch_enabled":False}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["preview","reserve","release"])
    p.add_argument("--task");p.add_argument("--owner");p.add_argument("--expected-head")
    a=p.parse_args();plan=json.loads((HERE/"backlog.json").read_text())
    repo=HERE.parent;worktrees=Path.home()/"Documents/Dvir-Core-worktrees"
    if a.action in ("reserve","release"):
        if not all((a.task,a.owner,a.expected_head)):p.error("reservation requires task, owner and expected HEAD")
        out=reserve(plan,repo,worktrees,ROOT,a.task,a.owner,a.expected_head) if a.action=="reserve" else release(ROOT,a.task,a.owner,a.expected_head)
    else:
        if any((a.task,a.owner,a.expected_head)):p.error("preview accepts no assignment arguments")
        ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
        out=preview(plan,repo,worktrees,ROOT);save(ROOT,"assignment-preview.json",out)
    print(json.dumps(out))
if __name__=="__main__":main()
