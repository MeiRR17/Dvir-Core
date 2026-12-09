"""Local Peekaboo stdio discovery and non-mutating desktop checks."""
import json,os,subprocess,tempfile,time
from pathlib import Path
from smoke import probe
EXE="/opt/homebrew/bin/peekaboo"
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
def inspect(args):
    p=subprocess.run([EXE,*args,"--json","--no-remote"],capture_output=True,text=True,timeout=12,check=True)
    result=json.loads(p.stdout)
    if not result.get("success"):raise RuntimeError("Peekaboo check failed")
    return result["data"]
def main():
    permissions={x["name"]:x["isGranted"] for x in inspect(["permissions"])["permissions"]}
    inspect(["screen","list"])
    inspect(["space","list"])
    with tempfile.TemporaryDirectory(prefix="dvir-peekaboo-") as d:
        r=probe(EXE,["mcp","serve","--transport","stdio","--no-remote"],d)
    e={"status":"mcp-handshake-passed","version":r["version"],"tool_count":len(r["tools"]),
       "permissions":permissions,"detail":"Local MCP discovery; screen and Spaces enumeration passed. No foreground or clipboard authority."}
    if not permissions.get("Screen Recording"):e["detail"]+=" Screen Recording consent missing."
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,p=tempfile.mkstemp(prefix="peekaboo-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":{"1":e}},f)
    os.replace(p,STATE/"peekaboo-adoption.json")
    print(json.dumps(e))
if __name__=="__main__":main()
