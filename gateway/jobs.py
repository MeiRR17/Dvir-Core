"""Persistent local task submission, polling and cooperative cancellation."""
import json, os, pathlib, subprocess, sys, time, uuid, fcntl, stat
import runtime as r
ACTIVE={"queued","running"}
def agent_submit(provider, prompt, reason, scope, effort="xhigh", resume_task=None):
    r.setup()
    if provider not in r.MODEL or effort not in r.EFFORT[provider]:
        raise ValueError("unsupported provider or effort")
    if scope not in ("synthetic","public") or not reason.strip() or not 0<len(prompt)<=24000:
        raise ValueError("approved scope, bounded prompt and reason required")
    if any(os.environ.get(k) for k in r.BAD_ENV):
        raise ValueError("credential/provider override present")
    if resume_task:
        prev=r.agent_status(resume_task)
        if prev.get("provider")!=provider or prev.get("scope")!=scope:
            raise ValueError("resume provider/scope mismatch")
    tid=str(uuid.uuid4())
    d={"task_id":tid,"provider":provider,"requested_model":r.MODEL[provider],
       "scope":scope,"effort":effort,"reason":reason,"status":"queued","submitted_at":time.time()}
    r.save(d)
    args={"provider":provider,"prompt":prompt,"reason":reason,"scope":scope,"effort":effort,
          "resume_task":resume_task,"_task_id":tid}
    try:
        p=subprocess.Popen([sys.executable,str(pathlib.Path(__file__).resolve()),"worker",tid],
            stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            start_new_session=True,env=r.env())
        with p.stdin as pipe:pipe.write(json.dumps(args).encode())
    except Exception as e:
        d.update(status="failed",error=type(e).__name__,finished_at=time.time());r.save(d)
        return d
    return {"task_id":tid,"status":"submitted","provider":provider}

def worker(tid):
    r.setup()
    with open(r.ROOT/"locks"/("job-"+str(uuid.UUID(tid))),"a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        d=r.agent_status(tid)
        try:
            a=json.load(sys.stdin)
            if a.get("_task_id")!=tid:raise ValueError("task mismatch")
            result=r.agent_prompt(**a)
            # Blocked/pre-start cancelled results do not create a runtime record.
            if "task_id" not in result:
                d.update(result,finished_at=time.time());r.save(d)
        except Exception as e:
            d=r.agent_status(tid);d.update(status="failed",error=type(e).__name__,finished_at=time.time());r.save(d)

def agent_task_status(task_id):
    d=r.agent_status(task_id)
    if d.get("status") in ACTIVE:
        d["cancellation_requested"]=r.cancellation_requested(task_id)
        if time.time()-d.get("started_at",d.get("submitted_at",time.time()))>240:
            # Report possible lost worker, never signal a stale/reused PID.
            d["warning"]="task exceeded expected worker lifetime; inspect locally"
    return d

def agent_task_output(task_id,offset=0):
    d=agent_task_status(task_id)
    text=d.get("result",d.get("partial_output",""))
    if type(offset) is not int or not 0<=offset<=len(text):raise ValueError("invalid offset")
    return {"task_id":task_id,"status":d["status"],"output":text[offset:offset+8000],"next_offset":min(len(text),offset+8000),"total_chars":len(text),"final":d["status"] not in ACTIVE}

def agent_cancel(task_id):
    d=r.agent_status(task_id)
    if d.get("status") not in ACTIVE:return {"task_id":task_id,"status":d["status"],"cancellation_requested":False}
    marker=r.ROOT/"cancel"/str(uuid.UUID(task_id))
    # Request cooperatively; never signal a PID from a persisted record.
    fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Invalid cancel marker")
    finally:os.close(fd)
    return {"task_id":task_id,"status":"cancellation_requested"}

def agent_history(limit=20):
    if type(limit) is not int or not 1<=limit<=100:raise ValueError("limit must be 1..100")
    records=[]
    for p in sorted((r.ROOT/"tasks").glob("*.json"),key=lambda x:x.stat().st_mtime,reverse=True)[:limit]:
        try:
            d=r.agent_status(p.stem)
            records.append({k:d.get(k) for k in ("task_id","provider","requested_model","effort","scope","status","started_at","finished_at")})
        except (OSError,ValueError,TypeError):continue
    return {"tasks":records}
if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1]!="worker":sys.exit(2)
    worker(sys.argv[2])
