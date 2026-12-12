"""Bounded scheduling observations, not filesystem locks or execution authority."""
from pathlib import PurePosixPath
import unicodedata

def key(path):
    # Conservative on case-insensitive macOS filesystems; no filesystem reads.
    return tuple(unicodedata.normalize("NFC",p).casefold() for p in PurePosixPath(path).parts)

def overlap(a,b):
    n=min(len(a),len(b))
    return n>0 and a[:n]==b[:n]

def annotate(plans, scopes):
    """Add only conflicting step identities, never disclose expected file names."""
    rows=[]
    for p in plans:
        for s in p["step_details"]:
            ident=(p["id"],s["id"])
            paths=[key(x) for x in scopes.get(ident,[])]
            s["coordination"]={"declared_paths":len(paths),"conflicts":[]}
            if s["status"] in ("pending","running") and p["status"]!="completed":
                rows.append((p,s,paths))
    for i,(p,s,paths) in enumerate(rows):
        for q,t,other in rows[i+1:]:
            if p["project"]!=q["project"] or not any(overlap(a,b) for a in paths for b in other):
                continue
            for src,dst,plan in ((s,t,q),(t,s,p)):
                src["coordination"]["conflicts"].append({
                    "plan_id":plan["id"],"step_id":dst["id"],"status":dst["status"],
                    "assigned":bool((dst.get("assignment") or {}).get("agent"))})
    return plans
