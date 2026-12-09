"""Fixed, local-only service lifecycle actions; no arbitrary shell commands."""
import json,secrets,subprocess
from pathlib import Path

KEYS={"uptime-kuma":8767,"activepieces":8768,"paperless":8769,"searxng":8770,"open-webui":8771}
TOKEN=secrets.token_urlsafe(32)

def permitted(headers,hosts):
    host=headers.get("Host","")
    token=headers.get("X-Dvir-Control","")
    if not isinstance(token,str) or not token.isascii():return False
    return (host in hosts and headers.get("Origin")=="http://"+host
            and headers.get("Sec-Fetch-Site")=="same-origin"
            and headers.get("Content-Type")=="application/json"
            and secrets.compare_digest(token,TOKEN))

def strict_json(raw):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError("Duplicate field")
            result[key]=value
        return result
    obj=json.loads(raw,object_pairs_hook=unique)
    return obj

def parse(raw):
    obj=strict_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"action","service"}:raise ValueError()
    if not isinstance(obj["service"],str) or obj["service"] not in KEYS:raise ValueError()
    if obj["action"] not in ("start","stop"):raise ValueError()
    return obj["action"],obj["service"]

def execute(action,key,root,controller):
    if action not in ("start","stop") or not isinstance(key,str) or key not in KEYS:
        return 400,{"ok":False,"message":"Unsupported service action."}
    try:
        data=json.loads((root/key/"verification.json").read_text())
        if not isinstance(data,dict) or data.get("status")!="http-verified":raise ValueError()
    except (OSError,ValueError,TypeError):
        return 409,{"ok":False,"message":"Service must pass commissioning first."}
    if not controller.is_file():return 503,{"ok":False,"message":"Controller unavailable."}
    try:
        p=subprocess.run(["/usr/bin/python3",str(controller),"start-installed" if action=="start" else "stop",key],
                         capture_output=True,text=True,timeout=360)
        if p.returncode!=0:return 409,{"ok":False,"message":"Action refused or failed. Another service may be active, or engine/images unavailable."}
        return 200,{"ok":True,"message":"Service action completed."}
    except (OSError,subprocess.TimeoutExpired):
        return 503,{"ok":False,"message":"Controller unavailable or timed out. Refresh status."}
