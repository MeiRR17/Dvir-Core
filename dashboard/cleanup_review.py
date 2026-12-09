"""Read-only cleanup review queue derived from local scan evidence."""
import json
from pathlib import Path

PROTECTED={"protected-model","personal-review","inventory-only"}
def build_queue(targets, duplicates):
    queue=[]
    for t in targets:
        policy=t.get("policy")
        if policy=="managed-cache":
            action="Use native cache prune after checking active jobs"
            category="cache"
        elif policy=="production-review":
            action="Check output references and retain approved versions"
            category="production"
        elif policy=="application-review":
            action="Check application-specific cleanup and active jobs"
            category="application"
        else:
            continue
        queue.append({"name":t["name"],"category":category,"observed_bytes":t["bytes"],
                      "complete":t["complete"],"action":action,"reclaimable_bytes":None,
                      "approval_required":True,"at":t.get("at")})
    if duplicates and duplicates.get("group_count",0)>0:
        queue.append({"name":"Exact duplicate candidates","category":"duplicates",
                      "observed_bytes":duplicates["logical_duplicate_bytes"],
                      "complete":not duplicates["partial"],"action":"Check references and APFS sharing before deleting any copy",
                      "approval_required":True,"reclaimable_bytes":None,"at":duplicates.get("at")})
    return sorted(queue,key=lambda r:r["observed_bytes"],reverse=True)

