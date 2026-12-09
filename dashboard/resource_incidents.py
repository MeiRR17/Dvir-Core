"""Derive bounded incident intervals from observed samples. No actuation."""
RULES={
 "storage_capacity":("disk_used_percent",90,88,"high"),
 "cpu_utilization":("cpu_busy_percent",85,75,"high"),
 "memory_diagnostic":("memory_free_percent",15,25,"low"),
}
def value(row,key):
    if key=="disk_used_percent":
        total=row.get("disk_total");free=row.get("disk_free")
        if type(total) in (int,float) and total>0 and type(free) in (int,float) and 0<=free<=total:return 100*(total-free)/total
        return None
    v=row.get(key)
    return v if type(v) in (int,float) and 0<=v<=100 else None
def derive(samples):
    results=[]
    for name,(key,enter,leave,direction) in RULES.items():
        high=direction=="high";pending=[];recovery=[];active=None;prev=None
        for row in samples:
            if row.get("source")!="launchd-sampler-v1":continue
            at=row["epoch"];v=value(row,key)
            if v is None or (prev is not None and at-prev>180):
                if active:
                    active.update(status="interrupted",last_observed=prev)
                    results.append(active);active=None
                pending=[];recovery=[]
            if v is None:prev=None;continue
            prev=at
            bad=v>=enter if high else v<=enter
            good=v<=leave if high else v>=leave
            if active:
                active["last_observed"]=at
                recovery=recovery+[at] if good else []
                if len(recovery)>=2:
                    active.update(status="recovered",recovered_at=at)
                    results.append(active);active=None;pending=[];recovery=[]
            else:
                pending=pending+[at] if bad else []
                if len(pending)>=3:
                    active={"kind":name,"status":"active","started_at":pending[0],"confirmed_at":at,"last_observed":at}
                    pending=[]
        if active:results.append(active)
    return sorted(results,key=lambda x:x["confirmed_at"],reverse=True)[:100]
