"""Provision isolated workstream checkouts without launching agents or installing dependencies."""
import argparse,json,os,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
REPO=HERE.parent
BASE=Path.home()/"Documents/Dvir-Core-worktrees"
def git(*args,cwd=REPO):
    return subprocess.run(["/usr/bin/git",*args],cwd=cwd,text=True,capture_output=True,check=True).stdout.strip()
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    if git("branch","--show-current")!="feature/macos-maintenance":
        raise SystemExit("Run only from maintenance integration checkout")
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise SystemExit("Insufficient disk reserve")
    data=json.loads((HERE/"backlog.json").read_text())
    head=git("rev-parse","HEAD")
    if BASE.is_symlink():raise SystemExit("Refusing symlink worktree root")
    if args.apply:BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
    rows=[]
    for group in data["workstreams"]:
        ident=group["id"]
        if ident not in {"A"+str(i) for i in range(10)}:raise ValueError("Invalid owner")
        branch="feature/macos-maintenance" if ident=="A0" else "workstream/dvir-core-"+ident.lower()
        path=REPO if ident=="A0" else BASE/ident.lower()
        if path.exists():
            if path.is_symlink() or git("branch","--show-current",cwd=path)!=branch:raise RuntimeError("Existing path does not match expected branch: "+ident)
            if git("rev-parse","--git-common-dir",cwd=path)!=git("rev-parse","--git-common-dir",cwd=REPO):
                # Resolve relative common-dir paths before comparing.
                def common(p):
                    return (p/git("rev-parse","--git-common-dir",cwd=p)).resolve()
                if common(path)!=common(REPO):raise RuntimeError("Unexpected repository: "+ident)
            state="existing"
        elif args.apply:
            branches=git("for-each-ref","--format=%(refname:short)","refs/heads/"+branch).splitlines()
            if branch in branches:git("worktree","add",str(path),branch)
            else:git("worktree","add","-b",branch,str(path),head)
            state="created"
        else:state="planned"
        rows.append({"workstream":ident,"branch":branch,"state":state,"head":git("rev-parse","HEAD",cwd=path) if path.exists() else head,
                     "issue_number":group.get("issue_number"),
                     "tasks":[t["id"] for t in data["tasks"] if t["workstream"]==ident]})
        print(ident,branch,state,flush=True)
    if args.apply:
        dest=Path.home()/"Library/Application Support/Dvir-Core/maintenance/workstreams.json"
        dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        tmp=dest.with_suffix(".tmp")
        with tmp.open("w") as f:json.dump({"worktrees":rows,"agents_launched":False},f,indent=2)
        tmp.chmod(0o600);os.replace(tmp,dest)
if __name__=="__main__":main()
