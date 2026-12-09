"""Read-only review policy. Unknown or conflicting targets fail closed."""
# Exact names and policies match maintenance/storage.py's configured targets.
POLICIES={
    "exports":"production-review","deliverables":"production-review","scratch":"production-review",
    "uv":"managed-cache","taamify":"application-review","library-caches":"application-review",
    "music-models":"protected-model","ollama":"protected-model","huggingface":"protected-model",
    "whisper":"protected-model","downloads":"personal-review","studio":"inventory-only","projects":"inventory-only",
}
PROTECTED={"protected-model","personal-review","inventory-only"}
def build_queue(targets, duplicates):
    queue=[]
    for t in targets:
        name=t.get("name");policy=POLICIES.get(name)
        if policy is None or policy!=t.get("policy"):continue
        if policy=="managed-cache":
            action="Use native cache prune after checking active jobs";category="cache"
        elif policy=="production-review":
            action="Check output references and retain approved versions";category="production"
        elif policy=="application-review":
            action="Check application-specific cleanup and active jobs";category="application"
        else:continue
        queue.append({"name":name,"category":category,"observed_bytes":t["bytes"],"measurement":"allocated",
                      "complete":t["complete"],"action":action,"reclaimable_bytes":None,
                      "approval_required":True,"backup_required":category!="cache","at":t.get("at")})
    if duplicates and duplicates.get("group_count",0)>0:
        queue.append({"name":"Exact duplicate candidates","category":"duplicates",
                      "observed_bytes":duplicates["logical_duplicate_bytes"],"measurement":"logical-duplicates",
                      "complete":not duplicates["partial"],"action":"Check references and APFS sharing before deleting any copy",
                      "approval_required":True,"backup_required":True,"reclaimable_bytes":None,"at":duplicates.get("at")})
    return sorted(queue,key=lambda r:r["observed_bytes"],reverse=True)
def protection(targets):
    return [{"name":t["name"],"policy":POLICIES.get(t["name"],"unknown"),"observed_bytes":t["bytes"],
             "reason":"Policy mismatch or unknown target" if POLICIES.get(t["name"])!=t.get("policy") else "Excluded from cleanup queue"}
            for t in targets if POLICIES.get(t["name"]) in PROTECTED or POLICIES.get(t["name"])!=t.get("policy")]
