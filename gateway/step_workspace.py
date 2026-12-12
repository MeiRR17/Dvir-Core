"""Owner-directed isolated Git checkout; not a sandbox or execution authorization."""
import argparse
import json
import os
import pathlib
import re
import stat
import subprocess
import tempfile
import time
import uuid
import plans
import projects
import runtime

AGENTS=("chatgpt","claude","codex")
SHA=re.compile(r"[0-9a-f]{40}")

def private(path):
    path.mkdir(mode=0o700,exist_ok=True)
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise PermissionError("unsafe workspace directory")
    return path

def git(cwd,*args):
    env={"PATH":"/usr/bin:/bin","HOME":str(runtime.ROOT),
         "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
    p=subprocess.run(["/usr/bin/git","-c","core.hooksPath=/dev/null","-c","init.templateDir=",
                      "-c","protocol.file.allow=always","-C",str(cwd),*args],
                     env=env,capture_output=True,text=True,timeout=120,check=True)
    return p.stdout.strip()

def root():
    runtime.setup()
    return private(private(runtime.ROOT)/"step-workspaces")

def prepare(plan_id,step_id,agent,base_sha,expected_revision,*,owner_approved=False):
    if owner_approved is not True:
        raise PermissionError("explicit local checkout approval required")
    if str(uuid.UUID(plan_id))!=plan_id or not plans.ID.fullmatch(step_id) or agent not in AGENTS or not SHA.fullmatch(base_sha):
        raise ValueError("invalid identity")
    if not isinstance(expected_revision,str) or not re.fullmatch(r"[0-9a-f]{32}",expected_revision):
        raise ValueError("assignment revision required")
    with plans.locked(plan_id) as p:
        d=plans.read(p)
        step=next((s for s in d["plan"]["steps"] if s["id"]==step_id),None)
        entry=d["steps"].get(step_id,{})
        assignment=entry.get("assignment") or {}
        if (not step or d["status"] not in ("approved","executing") or entry.get("status")!="pending"
            or any(d["steps"][x]["status"]!="done" for x in step["dependencies"])
            or assignment.get("agent")!=agent or assignment.get("revision")!=expected_revision):
            raise ValueError("step is not ready or assignment changed")
        source=projects.audit_root(d["project"])
        if git(source,"rev-parse","HEAD")!=base_sha:
            raise ValueError("source HEAD changed")
        parent=private(root()/plan_id)
        target=parent/step_id
        if target.exists() or target.is_symlink():
            raise ValueError("workspace already exists; preserve existing work")
        with tempfile.TemporaryDirectory(prefix=".prepare-",dir=parent) as tmp:
            staging=pathlib.Path(tmp)/"workspace"
            staging.mkdir(mode=0o700)
            checkout=staging/"checkout"
            checkout.mkdir(mode=0o700)
            git(checkout,"init","--quiet")
            git(checkout,"fetch","--no-tags","--no-recurse-submodules","--",str(source),base_sha)
            git(checkout,"checkout","--detach","--quiet",base_sha)
            if git(checkout,"rev-parse","HEAD")!=base_sha or git(checkout,"status","--porcelain"):
                raise ValueError("checkout verification failed")
            record={"plan_id":plan_id,"step_id":step_id,"project":d["project"],
                    "agent":agent,"assignment_revision":expected_revision,"plan_hash":d["plan_hash"],
                    "base_sha":base_sha,"created_at":time.time(),"execution_authorized":False}
            (staging/"manifest.json").write_text(json.dumps(record,sort_keys=True))
            staging.rename(target)
        return record

def observation(runtime_root,plan,step_id):
    """Metadata only; no checkout scan, no new directories."""
    try:
        parent=runtime_root/"step-workspaces"/plan["plan_id"]/step_id
        for path in (runtime_root/"step-workspaces",parent.parent,parent):
            s=path.lstat()
            if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
                raise ValueError("unsafe workspace")
        fd=os.open(parent/"manifest.json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077 or s.st_size>4096:
                raise ValueError("unsafe manifest")
            raw=f.read(4097)
        d=json.loads(raw)
        a=plan["steps"][step_id].get("assignment") or {}
        if (d["plan_id"]!=plan["plan_id"] or d["step_id"]!=step_id or d["project"]!=plan["project"]
            or d["plan_hash"]!=plan["plan_hash"] or d["agent"] not in AGENTS or not SHA.fullmatch(d["base_sha"])):
            raise ValueError("manifest mismatch")
        state="prepared" if (d["agent"],d["assignment_revision"])==(a.get("agent"),a.get("revision")) else "assignment_changed"
        return {"state":state,"base_sha":d["base_sha"],"agent":d["agent"],"checkout_reverified":False}
    except FileNotFoundError:
        return {"state":"not_prepared"}
    except (OSError,ValueError,TypeError,KeyError):
        return {"state":"unavailable"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("plan_id","step_id","agent","base_sha","expected_revision"):p.add_argument(field)
    p.add_argument("--approve-local-checkout",action="store_true")
    a=p.parse_args()
    print(json.dumps(prepare(a.plan_id,a.step_id,a.agent,a.base_sha,a.expected_revision,owner_approved=a.approve_local_checkout)))

if __name__=="__main__":main()
