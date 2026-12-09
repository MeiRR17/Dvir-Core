"""Bounded, read-only Git inventory. No remote fetch, shell or repository writes."""
from pathlib import Path
import subprocess,time,json,os,tempfile,hashlib,re,fcntl
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance/project-inventory.json"
ENV={"PATH":"/usr/bin:/bin","GIT_OPTIONAL_LOCKS":"0","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
def stable_id(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:24]
def git(p,args,end):
    remain=end-time.monotonic()
    if remain<=0:raise TimeoutError()
    r=subprocess.run(["/usr/bin/git","--no-optional-locks","-c","core.fsmonitor=false","-c","core.hooksPath=/dev/null","-C",str(p),*args],
                     capture_output=True,text=True,timeout=min(remain,2),env=ENV)
    return r.stdout.strip() if r.returncode==0 else None
def inspect(p,end,scope):
    head=git(p,["rev-parse","--short","HEAD"],end)
    branch=git(p,["symbolic-ref","--short","-q","HEAD"],end)
    common=git(p,["rev-parse","--git-common-dir"],end)
    log=git(p,["log","-5","--format=%h%x09%cI"],end)
    changes=git(p,["status","--porcelain","--untracked-files=no","--ignore-submodules=all"],end)
    commits=[]
    for line in (log or "").splitlines():
        cols=line.split("\t")
        if len(cols)==2 and re.fullmatch(r"[0-9a-f]{4,64}",cols[0]):commits.append({"head":cols[0],"at":cols[1]})
    return {"id":stable_id(scope+"/"+p.name),"name":p.name,"branch":branch or ("detached" if head else None),"head":head,
            "last_commit":commits[0]["at"] if commits else None,"commits":commits,
            "tracked_changes":len(changes.splitlines()) if changes is not None else None,
            "repository_id":stable_id((p/common).resolve()) if common else None}
def inventory(root,limit=60,seconds=5,worktree_root=None,plan=None):
    root=Path(root);end=time.monotonic()+seconds;out=[];partial=False
    if not root.is_dir():return {"projects":[],"partial":False,"available":False}
    try:paths=sorted(root.iterdir(),key=lambda p:p.name.casefold())
    except OSError:return {"projects":[],"partial":True,"available":False}
    for p in paths:
        if time.monotonic()>=end or len(out)>=limit:partial=True;break
        if p.is_symlink() or not p.is_dir() or not (p/".git").exists():continue
        try:
            out.append(inspect(p,end,"projects"))
        except (OSError,subprocess.TimeoutExpired,TimeoutError):partial=True
    mapped=[]
    # Only the explicitly defined Dvir-Core integration checkout receives roadmap ownership.
    integration=next((p for p in out if p["name"]=="Dvir-Core-maintenance" and p["branch"]=="feature/macos-maintenance"),None)
    if integration and integration["repository_id"] and isinstance(plan,dict) and worktree_root is not None:
        wt=Path(worktree_root)
        for group in plan.get("workstreams",[]):
            ident=group.get("id")
            if ident not in {"A"+str(i) for i in range(10)}:continue
            branch=group.get("branch")
            expected="feature/macos-maintenance" if ident=="A0" else "workstream/dvir-core-"+ident.lower()
            if branch!=expected:continue
            row=None
            try:
                if ident=="A0":row=integration
                elif not wt.is_symlink():
                    path=wt/ident.lower()
                    if path.is_dir() and not path.is_symlink() and (path/".git").exists():
                        row=inspect(path,end,"workstreams")
            except (OSError,subprocess.TimeoutExpired,TimeoutError):partial=True
            verified=bool(row and row["repository_id"]==integration["repository_id"] and row["branch"]==expected)
            mapped.append({"workstream":ident,"expected_branch":expected,"observed_branch":row["branch"] if row else None,
                           "head":row["head"] if verified else None,"verified":verified,"issue_number":group.get("issue_number"),
                           "task_ids":[t["id"] for t in plan.get("tasks",[]) if t.get("workstream")==ident]})
        integration["workstreams"]=mapped
    return {"projects":out,"partial":partial,"available":True}
def snapshot():
    try:
        d=json.loads(STATE.read_text())
        return d if isinstance(d,dict) else {"projects":[],"partial":True,"available":False}
    except (OSError,ValueError):return {"projects":[],"partial":True,"available":False}
def refresh(plan_path,root=None,worktree_root=None,state=None):
    """Fixed local inventory operation. No permission changes; preserve prior data on denial."""
    root=Path.home()/"Documents/Projects" if root is None else root
    worktree_root=Path.home()/"Documents/Dvir-Core-worktrees" if worktree_root is None else worktree_root
    state=STATE if state is None else state
    state.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (state.parent/"project-refresh.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 409,{"ok":False,"message":"Inventory refresh already running."}
        try:
            plan=json.loads(plan_path.read_text())
            data=inventory(root,seconds=40,worktree_root=worktree_root,plan=plan)
            if not data["available"] or not data["projects"]:
                return 409,{"ok":False,"message":"Project directory unavailable or empty. Prior snapshot retained. Refresh from the approved terminal."}
            data["at"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
            fd,tmp=tempfile.mkstemp(prefix=".project-inventory-",dir=state.parent)
            with os.fdopen(fd,"w") as f:json.dump(data,f)
            os.replace(tmp,state)
            return 200,{"ok":True,"message":"Project inventory refreshed"+(" (partial scan)." if data["partial"] else "."),
                        "projects":len(data["projects"]),"partial":data["partial"],"at":data["at"]}
        except (OSError,ValueError,TypeError,KeyError):
            return 409,{"ok":False,"message":"Inventory unavailable. Prior snapshot retained. Refresh from the approved terminal."}
def main():
    status,result=refresh(Path(__file__).resolve().parent.parent/"planning/backlog.json")
    print(json.dumps(result))
    if status!=200:raise SystemExit(1)
if __name__=="__main__":main()
