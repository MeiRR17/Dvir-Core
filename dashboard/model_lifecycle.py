"""Read-only local Ollama metrics and bounded, explicitly requested embedding warm-up.
No arbitrary model loading, pulling, generation or killing processes.
"""
import argparse,datetime,fcntl,json,math,os,re,shutil,stat,subprocess,tempfile,time,urllib.request,urllib.error
from pathlib import Path
MODEL="bge-m3:latest"
DIGEST="7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab"
ORIGIN="http://127.0.0.1:11434"
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
LEASE_SECONDS=30
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise urllib.error.URLError("Redirect refused")
def request(path,body=None):
    if path not in ("/api/tags","/api/ps","/api/embed") or (body is not None)!=(path=="/api/embed"):raise ValueError("Unsupported local API")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(ORIGIN+path,data=json.dumps(body).encode() if body is not None else None,headers={"Content-Type":"application/json"})
    with op.open(req,timeout=60 if body is not None else 3) as r:raw=r.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError("Response budget")
    return json.loads(raw)
def count(x):return x if type(x) is int and 0<=x<=2**63-1 else None
def stamp(x):
    if not isinstance(x,str) or len(x)>40:return None
    try:
        d=datetime.datetime.fromisoformat(x.replace("Z","+00:00"))
        return x if d.tzinfo is not None else None
    except ValueError:return None
def rows(data,loaded=False):
    items=data.get("models")
    if not isinstance(items,list) or len(items)>100:raise ValueError("Invalid inventory")
    out=[]
    for m in items:
        name=m.get("name")
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}",name):raise ValueError("Invalid model name")
        digest=m.get("digest")
        if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("Invalid digest")
        row={"name":name,"digest":digest,"size_bytes":count(m.get("size"))}
        if loaded:row.update(resident_reported_bytes=count(m.get("size_vram")),context_length=count(m.get("context_length")),expires_at=stamp(m.get("expires_at")))
        else:
            detail=m.get("details") or {}
            quant=detail.get("quantization_level")
            row.update(modified_at=stamp(m.get("modified_at")),quantization=quant if isinstance(quant,str) and re.fullmatch(r"[A-Za-z0-9_]{1,20}",quant) else None)
        out.append(row)
    if len({m["name"] for m in out})!=len(out):raise ValueError("Duplicate model")
    return out
def snapshot():
    try:
        installed=rows(request("/api/tags"));loaded=rows(request("/api/ps"),True)
        return {"at":time.time(),"available":True,"installed":installed,"loaded":loaded,
                "commissioned_model":MODEL,"commissioned_digest_present":any(m["name"]==MODEL and m["digest"]==DIGEST for m in installed),
                "load_policy":"Explicit terminal only; 30-second maximum requested idle lease; no automatic pull"}
    except (OSError,ValueError,TypeError,AttributeError,KeyError):return {"at":time.time(),"available":False,"installed":None,"loaded":None}
def gate():
    if shutil.disk_usage("/System/Volumes/Data").free<80*1024**3:raise ValueError("Disk reserve")
    p=subprocess.run(["/usr/bin/memory_pressure","-Q"],capture_output=True,text=True,timeout=5,check=True)
    m=re.search(r"System-wide memory free percentage:\s*(\d+)%",p.stdout)
    if not m or int(m[1])<25:raise ValueError("Memory diagnostic below gate")
    return int(m[1])
def owned(row):
    return row["name"]==MODEL and row["digest"]==DIGEST
def warm():
    before=snapshot()
    if not before["available"] or not before["commissioned_digest_present"] or before["loaded"]:raise ValueError("Expected installed commissioned model and idle Ollama")
    memory=gate()
    start=time.monotonic()
    result=request("/api/embed",{"model":MODEL,"input":"local synthetic warm-up","truncate":False,"keep_alive":str(LEASE_SECONDS)+"s"})
    vec=result.get("embeddings")
    if not isinstance(vec,list) or len(vec)!=1 or len(vec[0])!=1024 or any(type(x) not in (int,float) or not math.isfinite(x) for x in vec[0]):raise ValueError("Invalid embedding response")
    after=rows(request("/api/ps"),True)
    if len(after)!=1 or not owned(after[0]) or after[0]["expires_at"] is None:raise ValueError("Model lease observation not verified")
    return {"model":MODEL,"digest":DIGEST,"lease_seconds":LEASE_SECONDS,"expires_at":after[0]["expires_at"],
            "resident_reported_bytes":after[0]["resident_reported_bytes"],"wall_ms":round(1000*(time.monotonic()-start)),
            "memory_free_diagnostic_before":memory}
def lease_read():
    path=STATE/"model-lease.json"
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"r") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>8192:raise ValueError("Invalid lease")
        d=json.load(f)
    if not isinstance(d,dict) or d.get("model")!=MODEL or d.get("digest")!=DIGEST or not stamp(d.get("expires_at")):raise ValueError("Invalid lease identity")
    return d
def save(name,data):
    fd,tmp=tempfile.mkstemp(prefix=".model-",dir=STATE)
    try:
        with os.fdopen(fd,"w") as f:json.dump(data,f,allow_nan=False)
        os.replace(tmp,STATE/name)
    finally:Path(tmp).unlink(missing_ok=True)
def release(lease):
    # No forced unload: wait for the bounded idle expiry rather than interrupt
    # another client that may have begun using the model in the meantime.
    until=time.monotonic()+LEASE_SECONDS+10
    while time.monotonic()<until:
        loaded=rows(request("/api/ps"),True)
        if not any(owned(m) for m in loaded):return {"status":"released","observed_loaded":len(loaded),"forced_unload":False}
        if len(loaded)!=1 or loaded[0]["expires_at"]!=lease["expires_at"]:raise ValueError("Lease changed; refusing to interfere")
        time.sleep(1)
    raise TimeoutError("Model still loaded; no forced unload")
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["status","warm","release","commission"]);a=p.parse_args()
    if a.action=="status":print(json.dumps(snapshot()));return
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(STATE/"model-lifecycle.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,"a") as lock:
        st=os.fstat(lock.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.action in ("warm","commission"):
            lease=warm();save("model-lease.json",lease);print(json.dumps(lease),flush=True)
        else:lease=lease_read()
        if a.action in ("release","commission"):
            result=release(lease);print(json.dumps(result),flush=True)
            if a.action=="commission":
                save("model-lifecycle.json",{"at":time.time(),"status":"verified","warm":lease,"release":result,"model_downloads":0})
if __name__=="__main__":main()
