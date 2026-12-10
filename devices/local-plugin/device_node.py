#!/usr/bin/env python3
"""Dvir device enrollment and local MCP diagnostics. No listener or remote shell."""
import argparse, datetime, json, os, pathlib, platform, shutil, subprocess, sys, tempfile, uuid
import device_ops

ROOT=pathlib.Path.home()/".local"/"share"/"dvir-device"
CONFIG=ROOT/"node.json"
ROLES=("home-server","mobility","windows-worker","disaster-recovery","storage")
TOOLS=[
 {"name":"device_status","description":"Identify the current enrolled device and its local capabilities.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"device_projects","description":"List direct Git checkout names under the local Documents/Projects directory; no file contents.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"device_gateway_status","description":"Check whether the local Dvir Gateway installation and original launcher exist; no inference or process restart.","inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"device_checkout_diagnose","description":"Read tracked Git metadata from an explicitly targeted local device and trusted direct checkout. No arbitrary commands.","inputSchema":{"type":"object","properties":{"target_id":{"type":"string"},"project":{"type":"string"}},"required":["target_id","project"],"additionalProperties":False}}
]
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def enroll(role):
    if role not in ROLES:raise ValueError("unknown role")
    ROOT.mkdir(parents=True,mode=0o700,exist_ok=True)
    if CONFIG.exists():
        current=json.loads(CONFIG.read_text())
        if current.get("role")!=role:raise ValueError("existing enrollment has different role; review locally")
        return current
    data={"node_id":str(uuid.uuid4()),"role":role,"enrolled_at":now()}
    # Exclusive creation avoids silently replacing an existing node identity.
    with os.fdopen(os.open(CONFIG,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as f:json.dump(data,f)
    return data
def status():
    identity=json.loads(CONFIG.read_text()) if CONFIG.is_file() else None
    hardware={}
    if platform.system()=="Darwin":
        for k in ("hw.model","hw.memsize"):
            r=subprocess.run(["/usr/sbin/sysctl","-n",k],capture_output=True,text=True,timeout=5)
            if r.returncode==0:hardware[k]=r.stdout.strip()
    return {"identity":identity,"platform":platform.system(),"architecture":platform.machine(),
            "os_version":platform.release(),"hardware":hardware,
            "available_tools":{k:bool(shutil.which(k)) for k in ("git","ssh","adb","python3")},
            "transport":"local_stdio","observed_at":now(),"network_listener":False}
def projects():
    root=pathlib.Path.home()/"Documents"/"Projects"
    rows=[]
    if root.is_dir():
        for p in sorted(root.iterdir()):
            if p.is_dir() and not p.is_symlink() and (p/".git").exists():rows.append(p.name)
    return {"checkouts":rows,"scope":"inventory_only"}
def gateway_status():
    root=pathlib.Path.home()/"Documents"/"Projects"/"Dvir-Core"
    return {"gateway_checkout_present":(root/"gateway"/"call_mcp.py").is_file(),
            "legacy_launcher_present":(pathlib.Path.home()/".local/share/dvir-local-terminal/start-server.sh").is_file(),
            "scope":"presence_only_not_connectivity"}
def dispatch(req):
    method=req.get("method")
    if method=="initialize":
        requested=req.get("params",{}).get("protocolVersion")
        supported={"2024-11-05","2025-03-26","2025-06-18","2025-11-25"}
        return {"protocolVersion":requested if requested in supported else "2025-11-25","capabilities":{"tools":{}},"serverInfo":{"name":"Dvir Device Node","version":"0.2.0"}}
    if method=="ping":return {}
    if method=="tools/list":return {"tools":TOOLS}
    if method=="tools/call":
        args=req.get("params",{})
        if args.get("name")=="device_checkout_diagnose":
            values=args.get("arguments",{})
            if not isinstance(values,dict) or set(values)!={"target_id","project"} or not all(isinstance(v,str) for v in values.values()):
                raise ValueError("invalid arguments")
            identity=json.loads(CONFIG.read_text()) if CONFIG.is_file() else None
            result=device_ops.diagnose(identity,values["target_id"],pathlib.Path.home()/"Documents"/"Projects",values["project"])
            return {"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False)}],"isError":False}
        fn={"device_status":status,"device_projects":projects,"device_gateway_status":gateway_status}.get(args.get("name"))
        if fn is None or args.get("arguments",{})!={}:raise ValueError("unknown tool or arguments")
        return {"content":[{"type":"text","text":json.dumps(fn(),ensure_ascii=False)}],"isError":False}
    raise ValueError("unsupported method")
def serve():
    for line in sys.stdin:
        req={}
        try:
            req=json.loads(line)
            if not isinstance(req,dict):raise ValueError("invalid request")
            if "id" not in req:continue
            out={"jsonrpc":"2.0","id":req["id"],"result":dispatch(req)}
        except Exception as e:
            out={"jsonrpc":"2.0","id":req.get("id") if isinstance(req,dict) else None,"error":{"code":-32602,"message":type(e).__name__}}
        print(json.dumps(out,ensure_ascii=False),flush=True)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["enroll","status","serve"])
    parser.add_argument("--role",choices=ROLES)
    args=parser.parse_args()
    if args.action=="serve":serve()
    elif args.action=="status":print(json.dumps(status(),ensure_ascii=False))
    else:
        if args.role is None:parser.error("--role is required")
        print(json.dumps(enroll(args.role),ensure_ascii=False))
