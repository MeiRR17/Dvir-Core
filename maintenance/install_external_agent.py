"""Install an opt-in per-user, local-only display watcher."""
import os
import pathlib
import plistlib
import subprocess
import sys
import shutil
LABEL="com.dvircore.external-workspace"
p=pathlib.Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
log=pathlib.Path.home()/"Library/Application Support/Dvir-Core/maintenance/external-agent.err"
domain="gui/"+str(os.getuid())
if len(sys.argv)>1 and sys.argv[1]=="uninstall":
    subprocess.run(["/bin/launchctl","bootout",domain+"/"+LABEL],check=False)
    p.unlink(missing_ok=True)
    sys.exit(0)
if p.exists(): raise SystemExit("Existing agent; not overwritten")
runtime=log.parent/"agent-runtime"
runtime.mkdir(mode=0o700,parents=True,exist_ok=True)
for name in ("external_workspace.py","workspace.py","macos.py"):
    dst=runtime/name
    shutil.copyfile(pathlib.Path(__file__).with_name(name),dst)
    dst.chmod(0o600)
data={"Label":LABEL,"ProgramArguments":["/usr/bin/python3",str(runtime/"external_workspace.py"),"tick"],"RunAtLoad":True,"StartInterval":15,"LimitLoadToSessionType":"Aqua","StandardOutPath":"/dev/null","StandardErrorPath":str(log),"EnvironmentVariables":{"PYTHONDONTWRITEBYTECODE":"1"}}
with p.open("xb") as f: plistlib.dump(data,f)
try: subprocess.run(["/bin/launchctl","bootstrap",domain,str(p)],check=True)
except Exception:
    p.unlink(missing_ok=True)
    raise
