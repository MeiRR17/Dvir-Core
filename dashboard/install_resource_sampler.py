"""Install only the dedicated per-user resource sampler; no privileged operations."""
import os,plistlib,shutil,subprocess,sys
from pathlib import Path
LABEL="com.dvircore.resource-sampler"
BASE=Path.home()/"Library/Application Support/Dvir-Core/maintenance/resource-sampler"
PLIST=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
DOMAIN="gui/"+str(os.getuid())
SRC=Path(__file__).resolve().parent
if len(sys.argv)>1 and sys.argv[1]=="uninstall":
    if PLIST.exists():
        subprocess.run(["/bin/launchctl","bootout",DOMAIN+"/"+LABEL],check=True)
        PLIST.unlink()
    sys.exit(0)
if PLIST.exists():raise SystemExit("Existing sampler; not overwritten")
BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
for name in ("resource_sampler.py","resource_history.py","hardware.py","process_metrics.py"):
    dest=BASE/name
    shutil.copyfile(SRC/name,dest);dest.chmod(0o600)
PLIST.parent.mkdir(exist_ok=True)
with PLIST.open("xb") as f:
    plistlib.dump({"Label":LABEL,"ProgramArguments":["/usr/bin/python3",str(BASE/"resource_sampler.py")],
                   "RunAtLoad":True,"StartInterval":60,"LimitLoadToSessionType":"Aqua",
                   "StandardOutPath":"/dev/null","StandardErrorPath":"/dev/null",
                   "EnvironmentVariables":{"PYTHONDONTWRITEBYTECODE":"1"}},f)
try:subprocess.run(["/bin/launchctl","bootstrap",DOMAIN,str(PLIST)],check=True)
except Exception:PLIST.unlink(missing_ok=True);raise
