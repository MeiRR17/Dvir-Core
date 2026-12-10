"""Bounded local Docker diagnostics. Never expose environment, raw logs, or arbitrary commands."""
import json,os,re,subprocess,time,math
DOCKER="/opt/homebrew/bin/docker"
CONTEXT="colima-dvir-core"
KEYS={"uptime-kuma":8767,"activepieces":8768,"paperless":8769,"searxng":8770,"open-webui":8771}
LIMIT=256*1024
CID=re.compile(r"[a-f0-9]{12,64}\Z")
STATE={"created","running","paused","restarting","removing","exited","dead"}
HEALTH={"starting","healthy","unhealthy"}
def run(*args):
    env={**os.environ,"DOCKER_CONTEXT":CONTEXT}
    env.pop("DOCKER_HOST",None);env.pop("DOCKER_CONFIG",None)
    try:
        p=subprocess.run([DOCKER,"--context",CONTEXT,*args],env=env,capture_output=True,timeout=5)
        raw=p.stdout+(b"\n"+p.stderr if args[0]=="logs" and p.stderr else b"")
        if p.returncode or len(raw)>LIMIT:return None
        return raw.decode("utf-8",errors="replace")
    except (OSError,ValueError,subprocess.TimeoutExpired):return None
def integer(x):return x if type(x) is int and 0<=x<2**63 else None
def number(x):
    try:
        v=float(x.rstrip("%"))
        return v if math.isfinite(v) and v>=0 else None
    except (AttributeError,ValueError):return None
def bytesize(x):
    m=re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(B|kB|MB|GB|TB|KiB|MiB|GiB|TiB)",x.strip())
    if not m:return None
    units={"B":1,"kB":1000,"MB":1000**2,"GB":1000**3,"TB":1000**4,"KiB":1024,"MiB":1024**2,"GiB":1024**3,"TiB":1024**4}
    return int(float(m[1])*units[m[2]])
def log_counts(raw):
    if raw is None:return None
    lines=raw.splitlines()
    # Only categorical counts leave this function. Do not claim regex redaction is safe.
    return {"sample_lines":len(lines),"error_like":sum(bool(re.search(r"\b(error|fatal|critical|panic|traceback)\b",x,re.I)) for x in lines),
            "warning_like":sum(bool(re.search(r"\b(warn|warning)\b",x,re.I)) for x in lines),
            "oom_like":sum(bool(re.search(r"\b(oom|out of memory|oomkilled)\b",x,re.I)) for x in lines)}
def inspect_format():
    # Go template constructs only typed fields, not full docker inspect.
    return '{"state":{{json .State.Status}},"health":{{with index .State "Health"}}{{json .Status}}{{else}}null{{end}},"oom":{{json .State.OOMKilled}},"exit":{{json .State.ExitCode}},"restarts":{{json .RestartCount}},"memory":{{json .HostConfig.Memory}},"nano_cpus":{{json .HostConfig.NanoCpus}},"image":{{json .Image}},"privileged":{{json .HostConfig.Privileged}},"bindings":{{json .HostConfig.PortBindings}},"mount_types":[{{range $i,$m := .Mounts}}{{if $i}},{{end}}{{json $m.Type}}{{end}}]}'
def project(key,role,d,stats=None,logs=None):
    state=d.get("state");health=d.get("health")
    mounts=d.get("mount_types");bindings=d.get("bindings")
    image=d.get("image")
    bound=[];valid=True
    if bindings is None:bindings={}
    if not isinstance(bindings,dict):valid=False;bindings={}
    for group in bindings.values():
        if not isinstance(group,list):valid=False;continue
        for b in group:
            if not isinstance(b,dict):valid=False;continue
            bound.append(b.get("HostIp") in ("127.0.0.1","::1") and b.get("HostPort")==str(KEYS[key]))
    port_ok=valid and (bool(bound) and all(bound) if role=="app" else not bound)
    mem=None
    if stats:
        v=stats.get("MemUsage","").split("/")
        if len(v)==2:mem=bytesize(v[0])
    return {"service":key,"role":role,"state":state if isinstance(state,str) and state in STATE else "unknown","health":health if isinstance(health,str) and health in HEALTH and state=="running" else None,
            "oom_killed":d.get("oom") if type(d.get("oom")) is bool else None,"exit_code":integer(d.get("exit")),"restarts":integer(d.get("restarts")),
            "memory_limit_bytes":integer(d.get("memory")),"nano_cpus":integer(d.get("nano_cpus")),"memory_used_bytes":mem,
            "cpu_percent":number(stats.get("CPUPerc")) if stats else None,
            "image_id":image if isinstance(image,str) and re.fullmatch(r"sha256:[a-f0-9]{64}",image) else None,
            "privileged":d.get("privileged") if type(d.get("privileged")) is bool else None,
            "loopback_policy_ok":port_ok,"named_volumes_only":isinstance(mounts,list) and all(x=="volume" for x in mounts),"log_summary":logs}
def snapshot():
    try:
        raw=run("info","--format",'{{json .MemTotal}} {{json .NCPU}}')
        if raw is None:return None
        mem,cpu=map(int,raw.split())
        raw=run("ps","-a","--filter","label=com.docker.compose.project","--format",'{{.ID}} {{.Label "com.docker.compose.project"}} {{.Label "com.docker.compose.service"}}')
        if raw is None:return None
        entries=[]
        for line in raw.splitlines():
            fields=line.split()
            if len(fields)!=3:continue
            cid,name,role=fields
            key=name[5:] if name.startswith("dvir-") else ""
            if key in KEYS and role in (("app","broker") if key=="paperless" else ("app",)) and CID.fullmatch(cid):entries.append((cid,key,role))
        if len(entries)>12:return None
        stats={}
        if entries:
            raw=run("stats","--no-stream","--format","{{json .}}",*[x[0] for x in entries])
            if raw:
                for line in raw.splitlines():
                    obj=json.loads(line);stats[obj.get("ID",obj.get("Container"))]=obj
        result=[]
        for cid,key,role in entries:
            raw=run("inspect","--format",inspect_format(),cid)
            if raw is None:continue
            d=json.loads(raw)
            # Only count keyword classes; raw output never persisted or returned.
            logs=log_counts(run("logs","--tail","40",cid))
            result.append(project(key,role,d,stats.get(cid),logs))
        running=[x for x in result if x["state"]=="running"]
        limits=[x["memory_limit_bytes"] for x in running]
        return {"at":time.time(),"guest_memory_bytes":mem,"guest_cpus":cpu,"containers":result,"observed_complete":len(result)==len(entries),
                "running_limit_bytes":sum(limits) if len(result)==len(entries) and all(x is not None and x>0 for x in limits) else None,
                "raw_logs_exposed":False,"log_policy":"Docker tail 40, stdout and stderr combined; keyword counts only, not verified incidents"}
    except (ValueError,TypeError,KeyError,AttributeError):return None
if __name__=="__main__":print(json.dumps(snapshot(),allow_nan=False))
