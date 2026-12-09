"""Read-only, bounded Gateway metadata; never expose prompts, IDs, sessions or output."""
from collections import Counter
import json,math,os,shlex,subprocess,time,uuid,fcntl,stat
from pathlib import Path

MODELS={"claude":"claude-opus-5-5","codex":"gpt-6.2-astra"}
STATES={"queued","running","completed","completed_model_unverified","blocked","failed","cancelled"}
ACTIVE={"queued","running"}
LIMIT=100
def number(v):
    return v if type(v) in (int,float) and math.isfinite(v) and v>=0 else None

def worker_ids(raw,uid,script):
    """Recognize only the exact local Gateway worker invocation for our UID."""
    found=set()
    for line in raw.splitlines():
        parts=line.strip().split(None,1)
        if len(parts)!=2 or parts[0]!=str(uid):continue
        try:
            argv=shlex.split(parts[1])
            if len(argv)==4 and argv[1]==str(script) and argv[2]=="worker":
                found.add(str(uuid.UUID(argv[3])))
        except ValueError:continue
    return found

def observe_workers():
    try:
        p=subprocess.run(["/bin/ps","-ww","-axo","uid=,command="],capture_output=True,text=True,timeout=3)
        if p.returncode:return None
        return worker_ids(p.stdout,os.getuid(),Path.home()/"Documents/Projects/Dvir-Core/gateway/jobs.py")
    except (OSError,subprocess.TimeoutExpired):return None

def lock_observation(path):
    try:fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:return "not_present"
    except OSError:return "unknown"
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():return "unknown"
        try:fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:return "held"
        except OSError:return "unknown"
        return "not_held"
    finally:os.close(fd)

def summarize(root,workers=None,now=None):
    root=Path(root)
    now=time.time() if now is None else now
    if not root.is_dir():return None
    try:
        paths=sorted(root.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:LIMIT]
    except OSError:return None
    counts=Counter();providers=Counter();skipped=0
    recent=[];active_count=0;observed_count=0;unconfirmed_count=0;overdue_count=0;recovery_count=0
    by_provider={p:{"records":0,"verified":0,"unverified":0,"blocked":0,"failed":0} for p in MODELS}
    for p in paths:
        try:
            if p.is_symlink() or p.stat().st_size>2*1024*1024:
                skipped+=1;continue
            data=json.loads(p.read_text())
            if not isinstance(data,dict):raise ValueError()
            status=data.get("status")
            if not isinstance(status,str) or status not in STATES:status="unknown"
            provider=data.get("provider")
            if not isinstance(provider,str) or provider not in MODELS:provider="other"
            requested=data.get("requested_model")
            model=MODELS.get(provider)
            requested=model if model is not None and requested==model else None
            observed=data.get("observed_models")
            exact=requested is not None and observed==[requested]
            if status=="completed":identity="exact_response_metadata" if exact else "not_attested"
            elif status=="completed_model_unverified":identity="not_attested"
            else:identity="not_applicable"
            counts[status]+=1;providers[provider]+=1
            if provider in by_provider:
                a=by_provider[provider];a["records"]+=1
                if status=="completed" and exact:a["verified"]+=1
                elif status in ("completed","completed_model_unverified"):a["unverified"]+=1
                elif status in ("blocked","failed"):a[status]+=1
            start=number(data.get("started_at"))
            if start is None:start=number(data.get("submitted_at"))
            finish=number(data.get("finished_at"))
            worker="not_applicable";overdue=False;recovery="not_applicable"
            if status in ACTIVE:
                active_count+=1
                try:
                    tid=str(uuid.UUID(p.stem))
                    match=data.get("task_id")==tid and workers is not None and tid in workers
                except ValueError:match=False
                worker="observed" if match else "unconfirmed"
                observed_count+=int(match);unconfirmed_count+=int(not match)
                overdue=start is not None and now-start>240
                overdue_count+=int(overdue)
                lock="unknown"
                try:
                    tid=str(uuid.UUID(p.stem))
                    if data.get("task_id")==tid:lock=lock_observation(root.parent/"locks"/("job-"+tid))
                except ValueError:pass
                if lock=="held":recovery="worker_lock_held"
                elif match:recovery="worker_process_observed"
                elif overdue and workers is not None and data.get("execution_kind")=="queued_worker" and lock in ("not_held","not_present"):
                    recovery="recovery_review_required";recovery_count+=1
                elif overdue:recovery="overdue_unconfirmed"
                else:recovery="unconfirmed"

            if len(recent)<12:
                recent.append({"provider":provider,"requested_model":requested,"status":status,
                               "model_evidence":identity,"started_at":start,"finished_at":finish,
                               "duration_seconds":round(finish-start,1) if finish is not None and start is not None and finish>=start else None,
                               "worker":worker,"overdue":overdue,"recovery_observation":recovery})
        except (OSError,ValueError,TypeError):skipped+=1
    return {"sampled":sum(counts.values()),"status_counts":dict(counts),
            "provider_counts":dict(providers),"provider_summary":by_provider,"skipped":skipped,"limit":LIMIT,
            "recent":recent,"activity":{"recorded_active":active_count,"worker_observed":observed_count if workers is not None else None,
            "unconfirmed":unconfirmed_count,"overdue":overdue_count,"recovery_review_required":recovery_count,"process_probe_available":workers is not None},
            "observed_at":now}

def snapshot():
    return summarize(Path.home()/".local/share/dvir-agent-gateway/tasks",observe_workers())
