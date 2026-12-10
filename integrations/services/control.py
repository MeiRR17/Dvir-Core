"""Allowlisted on-demand local service commissioning; never mount host data."""
import argparse, fcntl, json, os, re, secrets, shutil, subprocess, tempfile, time
from pathlib import Path
import urllib.request
import urllib.error
from urllib.parse import urlsplit
BASE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/services"
DOCKER="/opt/homebrew/bin/docker"
COMPOSE="/opt/homebrew/bin/docker-compose"
CONTEXT="colima-dvir-core"
CATALOG=json.loads((BASE/"catalog.json").read_text())
DIGEST=re.compile(r"sha256:[0-9a-f]{64}\Z")

def run(args, timeout=30):
    env={**os.environ,"DOCKER_CONTEXT":CONTEXT}
    env.pop("DOCKER_HOST",None)
    p=subprocess.run([str(x) for x in args],env=env,capture_output=True,text=True,timeout=timeout)
    if p.returncode:raise RuntimeError("Command failed: "+str(args[0])+": "+p.stderr[-500:])
    return p.stdout

def pin(image):
    raw=json.loads(run([DOCKER,"manifest","inspect","--verbose",image],timeout=45))
    for entry in raw if isinstance(raw,list) else [raw]:
        desc=entry.get("Descriptor",{}); platform=desc.get("platform",{})
        digest=desc.get("digest","")
        if platform.get("os")=="linux" and platform.get("architecture")=="arm64" and DIGEST.fullmatch(digest):
            repo=image.rsplit(":",1)[0]
            return repo+"@"+digest
    raise RuntimeError("No verified ARM64 manifest for "+image)

def build(key, image, extra_image=None, values=None):
    cfg=CATALOG[key]; values=values or {}
    app={"image":image,"platform":"linux/arm64","restart":"no","ports":[f"127.0.0.1:{cfg['port']}:{cfg['container_port']}"],
         "mem_limit":cfg["memory"],"cpus":1.5,"security_opt":["no-new-privileges:true"],"environment":{},"volumes":[]}
    services={"app":app};volumes={}
    def volume(name,path,target=app):
        volumes[name]={};target.setdefault("volumes",[]).append(name+":"+path)
    if key=="uptime-kuma":
        volume("data","/app/data")
    elif key=="activepieces":
        volume("data","/root/.activepieces")
        app["environment"]={"AP_DB_TYPE":"PGLITE","AP_REDIS_TYPE":"MEMORY","AP_FRONTEND_URL":f"http://127.0.0.1:{cfg['port']}","AP_ENCRYPTION_KEY":values["encryption"],"AP_JWT_SECRET":values["jwt"],"AP_TELEMETRY_ENABLED":"false","AP_QUEUE_UI_ENABLED":"false","AP_WORKER_CONCURRENCY":"1"}
    elif key=="paperless":
        assert extra_image
        broker={"image":extra_image,"platform":"linux/arm64","restart":"no","mem_limit":"256m","security_opt":["no-new-privileges:true"]}
        services["broker"]=broker
        volume("broker","/data",broker)
        for name,path in (("data","/usr/src/paperless/data"),("media","/usr/src/paperless/media"),("consume","/usr/src/paperless/consume"),("export","/usr/src/paperless/export")):volume(name,path)
        app["depends_on"]=["broker"]
        app["environment"]={"PAPERLESS_REDIS":"redis://broker:6379","PAPERLESS_SECRET_KEY":values["secret"],"PAPERLESS_URL":f"http://127.0.0.1:{cfg['port']}","PAPERLESS_TASK_WORKERS":"1","PAPERLESS_THREADS_PER_WORKER":"1"}
    elif key=="searxng":
        volume("config","/etc/searxng");volume("cache","/var/cache/searxng")
        app["environment"]={"SEARXNG_SECRET":values["secret"],"SEARXNG_BASE_URL":f"http://127.0.0.1:{cfg['port']}/","SEARXNG_LIMITER":"false"}
    elif key=="open-webui":
        volume("data","/app/backend/data")
        # No default host Ollama exposure; explicitly configure a connection later.
        app["environment"]={"WEBUI_SECRET_KEY":values["secret"],"ENABLE_OLLAMA_API":"false","ENABLE_OPENAI_API":"false","ANONYMIZED_TELEMETRY":"false","DO_NOT_TRACK":"true"}
    return {"services":services,"volumes":volumes}

def save_json(path,value):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix=".write-",dir=path.parent)
    with os.fdopen(fd,"w") as f:json.dump(value,f,indent=2)
    os.replace(temp,path)

def compose(key,args,timeout=30):
    p=STATE/key/"compose.json"
    if not p.is_file():raise RuntimeError("Service not prepared")
    return run([COMPOSE,"-p","dvir-"+key,"-f",p,*args],timeout)
def prepare(key):
    folder=STATE/key;dest=folder/"compose.json"
    if dest.exists():
        compose(key,["config","--quiet"]);return {"status":"prepared-existing","service":key}
    image=pin(CATALOG[key]["image"])
    extra=pin("docker.io/library/redis:7.2-alpine") if key=="paperless" else None
    cfg=build(key,image,extra,{"encryption":secrets.token_hex(16),"jwt":secrets.token_hex(32),"secret":secrets.token_hex(32)})
    save_json(dest,cfg)
    try:compose(key,["config","--quiet"])
    except Exception:
        dest.unlink();raise
    return {"status":"prepared","service":key,"image":image}

def status(key):
    if not (STATE/key/"compose.json").is_file():return {"service":key,"status":"not-prepared"}
    try:
        out=compose(key,["ps","--status","running","--services"])
        return {"service":key,"status":"running" if "app" in out.splitlines() else "dependent-running" if out.strip() else "prepared-stopped"}
    except (RuntimeError,subprocess.TimeoutExpired):return {"service":key,"status":"prepared-engine-unavailable"}

class LoopbackRedirect(urllib.request.HTTPRedirectHandler):
    """Allow redirects only to the same service origin; never fetch another host."""
    def __init__(self,port):
        self.origin="127.0.0.1:"+str(port)
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target=urlsplit(newurl)
        if target.scheme!="http" or target.netloc!=self.origin:
            raise urllib.error.HTTPError(req.full_url,code,"Redirect outside service origin refused",headers,fp)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def verify(key):
    # Check actual app container and published binding, not broker containers.
    ids=compose(key,["ps","--status","running","-q","app"]).splitlines()
    if len(ids)!=1:raise RuntimeError("Expected exactly one running app container")
    obj=json.loads(run([DOCKER,"inspect",ids[0]]))[0]
    port=CATALOG[key]["port"]
    internal=str(CATALOG[key]["container_port"])+"/tcp"
    bindings=obj.get("NetworkSettings",{}).get("Ports",{}).get(internal) or []
    if not bindings or any(b.get("HostIp") not in ("127.0.0.1","::1") or b.get("HostPort")!=str(port) for b in bindings):
        raise RuntimeError("Container loopback binding not confirmed")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),LoopbackRedirect(port))
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        state=json.loads(run([DOCKER,"inspect","--format","{{json .State}}",ids[0]]))
        if not state.get("Running"):
            raise RuntimeError("Application stopped during startup"+(" (OOM)" if state.get("OOMKilled") else ""))
        p=subprocess.run(["/usr/sbin/lsof","-nP",f"-iTCP:{port}","-sTCP:LISTEN"],capture_output=True,text=True,timeout=5)
        lines=p.stdout.splitlines()[1:]
        if lines and any(not any(x in line for x in (f"127.0.0.1:{port} (LISTEN)",f"[::1]:{port} (LISTEN)")) for line in lines):
            raise RuntimeError("Non-loopback listener found")
        if lines:
            try:
                with opener.open(f"http://127.0.0.1:{port}/",timeout=4) as response:
                    if response.status<400:
                        return {"service":key,"status":"http-verified","port":port,
                                "at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
            except (OSError,urllib.error.URLError):pass
        time.sleep(2)
    raise RuntimeError("HTTP readiness or host loopback binding not confirmed")

def resource_gate(key):
    # Reserve guest overhead in addition to the fixed app/broker limits.
    gib=1024**3
    budgets={"uptime-kuma":768*1024**2,"activepieces":3*gib,"paperless":2*gib+256*1024**2,"searxng":768*1024**2,"open-webui":2*gib}
    total=int(run([DOCKER,"info","--format","{{.MemTotal}}"]).strip())
    if total<budgets[key]+512*1024**2:raise RuntimeError("Guest memory budget insufficient")
    pressure=subprocess.run(["/usr/bin/memory_pressure","-Q"],capture_output=True,text=True,timeout=5,check=True)
    m=re.search(r"System-wide memory free percentage:\s*(\d+)%",pressure.stdout)
    if not m or int(m[1])<25:raise RuntimeError("Host memory diagnostic below threshold")

def start(key,installed_only=False):
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise RuntimeError("Insufficient host disk reserve")
    # Fail closed if engine state cannot be determined.
    run([DOCKER,"info","--format","{{.ServerVersion}}"])
    for k in CATALOG:
        if k==key:continue
        state=status(k)["status"]
        if state not in ("not-prepared","prepared-stopped"):raise RuntimeError("Other service active or status unknown")
    if status(key)["status"]!="prepared-stopped":raise RuntimeError("Service must be prepared and stopped")
    resource_gate(key)
    if not (STATE/key/"compose.json").exists():raise RuntimeError("Prepare service first")
    try:
        compose(key,["up","-d","--no-build"]+(["--pull","never"] if installed_only else []),timeout=120 if installed_only else 600)
        evidence=verify(key)
        save_json(STATE/key/"verification.json",evidence)
        return evidence
    except Exception:
        try:compose(key,["stop"],timeout=60)
        except Exception:pass
        raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["prepare","start","start-installed","stop","status","verify"])
    p.add_argument("service",choices=CATALOG)
    a=p.parse_args()
    if a.action=="prepare":out=prepare(a.service)
    elif a.action=="status":out=status(a.service)
    else:
        STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
        with (STATE/"control.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if a.action in ("start","start-installed"):out=start(a.service,installed_only=a.action=="start-installed")
            elif a.action=="verify":
                out=verify(a.service)
                save_json(STATE/a.service/"verification.json",out)
            else:compose(a.service,["stop"],timeout=60);out=status(a.service)
    print(json.dumps(out))
if __name__=="__main__":main()
