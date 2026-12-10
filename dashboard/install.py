"""Deploy read-only local dashboard with a per-user LaunchAgent."""
import os,plistlib,shutil,subprocess,sys
from pathlib import Path
SRC=Path(__file__).resolve().parent
BASE=Path.home()/"Library/Application Support/Dvir-Core/dashboard"
LABEL="com.dvircore.dashboard"
PLIST=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
DOMAIN="gui/"+str(os.getuid())
if len(sys.argv)>1 and sys.argv[1]=="uninstall":
    subprocess.run(["/bin/launchctl","bootout",DOMAIN+"/"+LABEL],check=False)
    PLIST.unlink(missing_ok=True);sys.exit(0)
if PLIST.exists():raise SystemExit("Existing dashboard; uninstall service before upgrading")
BASE.mkdir(mode=0o700,parents=True,exist_ok=True)
for name in ("server.py","api_contract.py","hardware.py","model_lifecycle.py","knowledge_actions.py","research_import.py","workflow_actions.py","gateway_status.py","plan_overview.py","project_inventory.py","resource_history.py","resource_incidents.py","service_actions.py","service_diagnostics.py","cleanup_review.py","index.html","app.js","registry.json","tabler.min.css","TABLER-LICENSE"):
    dest=BASE/name
    shutil.copyfile(SRC/name,dest);dest.chmod(0o600)
shutil.copyfile(SRC.parent/"integrations/knowledge/pdf_extract.py",BASE/"pdf_extract.py")
(BASE/"pdf_extract.py").chmod(0o600)
roadmap=SRC.parent/"planning/backlog.json"
if roadmap.is_file():
    shutil.copyfile(roadmap,BASE/"roadmap.json")
    (BASE/"roadmap.json").chmod(0o600)
controller=BASE/"service-controller"
controller.mkdir(mode=0o700,exist_ok=True)
for name in ("control.py","catalog.json"):
    dest=controller/name
    shutil.copyfile(SRC.parent/"integrations/services"/name,dest);dest.chmod(0o600)
PLIST.parent.mkdir(exist_ok=True)
with PLIST.open("xb") as f:plistlib.dump({"Label":LABEL,"ProgramArguments":["/usr/bin/python3",str(BASE/"server.py")],"RunAtLoad":True,"KeepAlive":False,"LimitLoadToSessionType":"Aqua","StandardOutPath":"/dev/null","StandardErrorPath":str(BASE/"server.err")},f)
try:subprocess.run(["/bin/launchctl","bootstrap",DOMAIN,str(PLIST)],check=True)
except Exception:PLIST.unlink(missing_ok=True);raise

