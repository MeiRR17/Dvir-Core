"""Explicit native read-only Gateway probe; writes only sanitized local status."""
import json,math,os,subprocess,tempfile,time,re
from pathlib import Path
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
GATEWAY=Path.home()/"Documents/Projects/Dvir-Core/gateway"
PYTHON=Path.home()/".local/share/dvir-local-terminal/venv311/bin/python"
def call(tool,args=None):
    try:
        p=subprocess.run([str(PYTHON),str(GATEWAY/"call_mcp.py")],
                         input=json.dumps({"tool":tool,"arguments":args or {}}),
                         capture_output=True,text=True,timeout=65,check=True)
        d=json.loads(p.stdout)
        return d["result"] if d.get("isError") is False and isinstance(d.get("result"),dict) else {}
    except (OSError,subprocess.SubprocessError,ValueError,KeyError):return {}
def flag(v):
    return v if type(v) is bool else None
def percent(v):
    return v if type(v) in (float,int) and math.isfinite(v) and 0<=v<=100 else None
def clean(health,usage,claude,now):
    providers={}
    for name,pattern,method in (("claude",r"[0-9]+\.[0-9]+\.[0-9]+ \(Claude Code\)","claude.ai"),("codex",r"codex-cli [0-9]+\.[0-9]+\.[0-9]+","chatgpt")):
        d=(health.get("providers") or {}).get(name) or {}
        v=d.get("version");auth=d.get("auth") or {}
        providers[name]={"version":v if isinstance(v,str) and re.fullmatch(pattern,v) else None,
                         "subscription_authenticated":flag(auth.get("ok")) if auth.get("method")==method else False if auth else None}
    stamp=usage.get("checked_at")
    fresh=type(stamp) in (int,float) and math.isfinite(stamp) and 0<=now-stamp<=60 and usage.get("source")=="native app-server"
    windows=usage.get("used_percent")
    codex={"status":"observed" if fresh else "unknown",
           "used_percent":[percent(x) for x in windows] if fresh and isinstance(windows,list) and len(windows)==2 else [None,None],
           "ordinary_usage_allowed":flag(usage.get("ordinary_usage_allowed")) if fresh else None,
           "credits_present":flag(usage.get("credits_present")) if fresh else None,
           "quota_exhausted":flag(usage.get("quota_exhausted")) if fresh else None,
           "checked_at":stamp if fresh else None,
           "plan":"plus" if fresh and usage.get("plan")=="plus" and usage.get("auth")=="chatgpt" else None}
    return {"observed_at":now,"providers":providers,"credential_overrides_present":flag(health.get("credential_overrides_present")),
            "codex_quota":codex,"claude_quota":{"status":"unknown","detail":"No verified read-only quota RPC"},
            "billing_note":"Account billing switches are not independently verified; this snapshot is not authorization for inference."}
def main():
    health=call("agent_health");usage=call("agent_usage",{"provider":"codex"});claude=call("agent_usage",{"provider":"claude"})
    data=clean(health,usage,claude,time.time())
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix=".gateway-probe-",dir=ROOT)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(path,ROOT/"gateway-probe.json")
    print(json.dumps(data))
if __name__=="__main__":main()
