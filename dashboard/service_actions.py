"""Fixed, local-only service lifecycle actions; no arbitrary shell commands."""
import json,secrets,subprocess,datetime,stat,os
from pathlib import Path

KEYS={"uptime-kuma":8767,"activepieces":8768,"paperless":8769,"searxng":8770,"open-webui":8771}
TOKEN=secrets.token_urlsafe(32)

def permitted(headers,hosts):
    # Reject ambiguous framing and duplicate security headers before processing.
    if headers.get("Transfer-Encoding") is not None:return False
    if hasattr(headers,"get_all"):
        for name in ("Host","Origin","Sec-Fetch-Site","Content-Type","X-Dvir-Control","Content-Length"):
            if len(headers.get_all(name,[]))!=1:return False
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
    def invalid_constant(value):raise ValueError("Non-finite JSON constant")
    obj=json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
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
        path=root/key/"verification.json"
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"r") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>8192:raise ValueError()
            data=strict_json(f.read(8193))
        if not isinstance(data,dict) or data.get("status")!="http-verified" or data.get("service")!=key or data.get("port")!=KEYS[key]:raise ValueError()
        stamp=datetime.datetime.fromisoformat(data["at"].replace("Z","+00:00"))
        if stamp.tzinfo is None or stamp>datetime.datetime.now(datetime.timezone.utc):raise ValueError()
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return 409,{"ok":False,"message":"Service must pass commissioning first."}
    if not controller.is_file():return 503,{"ok":False,"message":"Controller unavailable."}
    try:
        p=subprocess.run(["/usr/bin/python3",str(controller),"start-installed" if action=="start" else "stop",key],
                         capture_output=True,text=True,timeout=360)
        if p.returncode!=0:return 409,{"ok":False,"message":"Action refused or failed. Another service may be active, or engine/images unavailable."}
        return 200,{"ok":True,"message":"Service action completed."}
    except (OSError,subprocess.TimeoutExpired):
        return 503,{"ok":False,"message":"Controller unavailable or timed out. Refresh status."}
