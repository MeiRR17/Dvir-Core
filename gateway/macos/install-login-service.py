"""Install only Dvir Workflow user login jobs; no sudo, agent inference or network exposure."""
import os, pathlib, plistlib, subprocess, sys, time, uuid
HOME=pathlib.Path.home()
APP=HOME/"Applications/Dvir Workflow.app"
SCRIPT=APP/"Contents/Resources/gateway/workflow_lifecycle.py"
PYTHON=HOME/".local/share/dvir-local-terminal/venv311/bin/python"
AGENTS=HOME/"Library/LaunchAgents"
DOMAIN=f"gui/{os.getuid()}"
SERVER="local.dvir.workflow.gateway"
UI="local.dvir.workflow.login"
def run(*args,check=True):
    return subprocess.run(args,check=check,capture_output=True,text=True,timeout=30)
def loaded(label):
    return run("/bin/launchctl","print",f"{DOMAIN}/{label}",check=False).returncode==0
def health():
    result=run(str(PYTHON),"-B","-s",str(SCRIPT),"health",check=False)
    return result.returncode==0
def install():
    if sys.platform!="darwin" or os.getuid()==0:raise ValueError("macOS user required")
    if not SCRIPT.is_file() or not PYTHON.is_file():raise ValueError("Installed app/Python missing")
    run("/usr/bin/codesign","--verify","--strict",str(APP))
    AGENTS.mkdir(exist_ok=True)
    jobs={
      SERVER:{"Label":SERVER,"ProgramArguments":[str(PYTHON),"-B","-s",str(SCRIPT),"_worker",uuid.uuid4().hex],
        "RunAtLoad":True,"KeepAlive":True,"ThrottleInterval":30,
        "EnvironmentVariables":{"PYTHONDONTWRITEBYTECODE":"1","PYTHONNOUSERSITE":"1"}},
      UI:{"Label":UI,"ProgramArguments":["/usr/bin/open","-g",str(APP)],"RunAtLoad":True}}
    paths={label:AGENTS/(label+".plist") for label in jobs}
    if any(p.exists() or p.is_symlink() or loaded(label) for label,p in paths.items()):
        raise ValueError("Existing Workflow login job; inspect before replacing")
    # Stop only the existing managed Workflow instance. Never kill unrelated listeners.
    run(str(PYTHON),"-B","-s",str(SCRIPT),"stop")
    created=[]; started=[]
    try:
        for label,job in jobs.items():
            path=paths[label]
            with path.open("xb") as stream:plistlib.dump(job,stream)
            created.append(path);path.chmod(0o600)
            run("/usr/bin/plutil","-lint",str(path))
        run("/bin/launchctl","bootstrap",DOMAIN,str(paths[SERVER]));started.append(SERVER)
        for _ in range(40):
            if health():break
            time.sleep(.25)
        else:raise RuntimeError("Managed gateway did not become healthy")
        run("/bin/launchctl","bootstrap",DOMAIN,str(paths[UI]));started.append(UI)
        print("Installed login jobs:",SERVER,UI)
        print("Gateway healthy under launchd:",health())
    except Exception:
        for label in reversed(started):run("/bin/launchctl","bootout",f"{DOMAIN}/{label}",check=False)
        for path in created:path.unlink(missing_ok=True)
        run(str(PYTHON),"-B","-s",str(SCRIPT),"start",check=False)
        raise
if __name__=="__main__":install()
