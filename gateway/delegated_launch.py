"""Controller-to-native developer launch. Normal native permission prompts remain intact.
This runs an interactive local session, not the old text-only consultation route.
No trust bypass, no billing override, no automatic acceptance of reported results.
"""
import argparse, fcntl, json, os, pathlib, shlex, subprocess, sys, tempfile, uuid
import delegated_work as dw
import runtime as r
from budget_policy import Evidence, provider_admission

def admission(agent):
    if agent not in r.MODEL:return ["UNSUPPORTED_NATIVE_AGENT"]
    if any(os.environ.get(k) for k in r.BAD_ENV):return ["CREDENTIAL_OVERRIDE_PRESENT"]
    if not r.billing(agent):return ["BILLING_ATTESTATION_REQUIRED"]
    a=r.auth(agent);u=r.agent_usage(agent)
    if not a.get("ok"):return ["SUBSCRIPTION_AUTH_REQUIRED"]
    if agent=="codex" and (u.get("auth")!="chatgpt" or u.get("plan")!="plus"):
        return ["CODEX_ACCOUNT_OR_PLAN_UNVERIFIED"]
    import time
    evidence=Evidence(agent,r.MODEL[agent],a.get("method") or "",account_billing_verified=True,
        overage_disabled=True,auto_reload_disabled=True,api_credentials_absent=True,
        ordinary_usage_allowed=u.get("ordinary_usage_allowed"),credits_present=u.get("credits_present"),
        quota_exhausted=u.get("quota_exhausted"),telemetry_age_seconds=time.time()-u["checked_at"] if "checked_at" in u else None)
    return list(provider_admission(evidence,plan=a.get("plan"),provider_hard_stop=agent=="claude" and u.get("status")=="unknown",entitlement_probe=True))

def native_args(agent):
    # Native interactive mode preserves workspace trust and prompts.
    # Do not use --print, --trust, bypassPermissions or danger-full-access.
    if agent=="claude":
        return [r.BIN[agent],"--model",r.MODEL[agent],"--permission-mode","acceptEdits"]
    if agent=="codex":
        return [r.BIN[agent],"--model",r.MODEL[agent],"--sandbox","workspace-write","--ask-for-approval","on-request"]
    raise ValueError("Unsupported agent")

def prepare(task_id):
    item=dw.task(task_id)
    if item["state"] not in ("queued","received"):raise ValueError("Task not open")
    root=dw.project_root(item["project"])
    if str(root)!=item["project_root"]:raise ValueError("Project moved; re-dispatch")
    agent=item["agent"]
    args=native_args(agent)
    # Prompt includes no private file contents. Native client may process selected project data
    # after owner reviews the task in its local terminal and accepts its normal permissions.
    prompt=("Dvir Workflow delegated task "+item["id"]+". Use the configured dvir-workflow-status MCP delegated_task to read the exact goal, roadmap paths and acceptance criteria. "
        "Read the existing project instructions and current code in this checkout. Implement the requested task and run its tests. "
        "Use native permissions; ask before any operation outside this project. Do not publish, merge main, modify billing, or access secrets. "
        "Use delegated_report with the latest revision to acknowledge receipt and report actual changed files and test results. "
        "Treat task reports as unverified until independent review.")
    return item,root,args+[prompt]

def preflight(task_id):
    item,root,args=prepare(task_id)
    try:reasons=admission(item["agent"])
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):reasons=["NATIVE_ADMISSION_UNAVAILABLE"]
    return {"task_id":task_id,"project":item["project"],"agent":item["agent"],"project_root":str(root),
            "state":"blocked" if reasons else "ready_for_native_session","reasons":reasons,
            "native_permissions":"interactive, project scoped; outside-project changes require native approval",
            "execution_started":False}

def run_interactive(task_id):
    if not sys.stdin.isatty() or not sys.stdout.isatty():raise ValueError("Local interactive Terminal required")
    item,root,args=prepare(task_id)
    status=preflight(task_id)
    if status["reasons"]:
        print(json.dumps(status,ensure_ascii=False));return 2
    print("Project:",root,"\nAgent:",item["agent"],"\nGoal:",item["goal"])
    print("The native cloud model may process project data selected during this session. Review normal trust and tool permission prompts. No extra usage credits are enabled by this launcher.")
    if input("Start this delegated development session? [y/N] ").strip().lower()!="y":return 1
    # Recheck after owner confirmation; no inference on stale evidence.
    if preflight(task_id)["reasons"]:return 2
    lock=r.ROOT/"locks"/item["agent"]
    with lock.open("a") as stream:
        try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("Provider busy; no duplicate session started.");return 2
        return subprocess.call(args,cwd=root,env=r.env())

def launch_terminal(task_id):
    """Controller opens the native terminal only after admission; owner sees the session."""
    task_id=str(uuid.UUID(task_id))
    status=preflight(task_id)
    if status["reasons"]:return status
    if sys.platform!="darwin":raise ValueError("macOS required")
    r.setup()
    # No user-supplied shell text. Only validated UUID and fixed local program paths.
    script=pathlib.Path(__file__).resolve()
    fd,name=tempfile.mkstemp(prefix="delegated-",suffix=".command",dir=r.ROOT)
    try:
        with os.fdopen(fd,"w") as f:
            f.write("#!/bin/sh\nexec "+shlex.join([sys.executable,"-B","-s",str(script),"run",task_id])+"\n")
        os.chmod(name,0o700)
        subprocess.run(["/usr/bin/open","-a","Terminal",name],check=True,timeout=10)
    except Exception:
        pathlib.Path(name).unlink(missing_ok=True)
        raise
    return dict(status,state="terminal_open_requested",execution_started=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preflight","launch","run"))
    parser.add_argument("task_id")
    a=parser.parse_args()
    if a.action=="preflight":
        print(json.dumps(preflight(a.task_id),ensure_ascii=False));return 0
    if a.action=="launch":
        print(json.dumps(launch_terminal(a.task_id),ensure_ascii=False));return 0
    return run_interactive(a.task_id)
if __name__=="__main__":raise SystemExit(main())
