"""Bounded process snapshot, current user only; no arguments, paths, or control."""
import math,os,re
def parse(raw,uid,limit=12):
    if raw is None:return None
    rows=[]
    for line in raw.splitlines():
        fields=line.strip().split(None,4)
        if len(fields)!=5:continue
        pid,owner,cpu,rss,exe=fields
        try:
            if int(owner)!=uid or int(pid)<=0:continue
            cpu=float(cpu);rss=int(rss)
            if not math.isfinite(cpu) or cpu<0 or rss<0:continue
        except ValueError:continue
        name=os.path.basename(exe)
        name=re.sub(r"[\x00-\x1f\x7f]","?",name)[:80]
        if name:rows.append({"name":name,"cpu_percent":cpu,"rss_bytes":rss*1024})
    return {"count":len(rows),"top_cpu":sorted(rows,key=lambda x:x["cpu_percent"],reverse=True)[:limit],
            "top_rss":sorted(rows,key=lambda x:x["rss_bytes"],reverse=True)[:limit]}
