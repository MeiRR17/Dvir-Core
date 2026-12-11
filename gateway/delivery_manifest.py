"""Metadata-only, bounded project delivery manifest. Not an approval or file archive."""
import hashlib
import json
import re
from datetime import datetime,timezone
from commit_verification import TARGETS

def build_delivery(snapshot,project):
    if not isinstance(project,str) or not 1<=len(project)<=120:
        raise ValueError("Invalid project")
    overview=next((p for p in snapshot["project_overview"] if p["project"]==project),None)
    quality=next((p for p in snapshot["quality_gates"]["projects"] if p["project"]==project),None)
    verification=next((p for p in snapshot["project_verification"]["projects"] if p["project"]==project),None)
    if overview is None or verification is None:
        raise ValueError("Project not visible")
    plans=[p for p in snapshot["plans"] if p["project"]==project]
    keys={(p["id"],s["id"]) for p in plans for s in p["step_details"]}
    target=TARGETS.get(project)
    evidence=snapshot["evidence"]
    refs=[]
    if evidence["state"]=="available":
        for e in evidence["records"]:
            if (e["project"]!=project or e["source"]!="controller" or e["link_state"]!="matched"
                or (e["plan_id"],e["step_id"]) not in keys):
                continue
            ref={k:e[k] for k in ("run_id","evidence_id","plan_id","step_id","status","observed_at_utc",
                                  "commit_sha","artifact_registered","screenshot_registered")}
            sha=e["commit_sha"]
            ref["commit_url"]=("https://github.com/"+target[0]+"/commit/"+sha
                               if target and isinstance(sha,str) and re.fullmatch(r"[0-9a-f]{40}",sha) else None)
            ref["artifact_reverified"]=False
            ref["commit_reverified"]=False
            ref["ci_reverified"]=False
            refs.append(ref)
    registry=snapshot.get("remediation_registry",{})
    baselines=[{"baseline_id":r["baseline_id"],"registered_at_utc":r["registered_at_utc"],
                "plan_hash":r["plan_hash"],"execution_link":r["execution_link"],
                "reassessment":r["reassessment"]}
               for r in registry.get("records",[]) if r["project"]==project]
    package={"schema_version":1,"kind":"project_delivery_manifest","project":project,
             "generated_at_utc":datetime.now(timezone.utc).isoformat(),
             "overview":{k:overview[k] for k in ("plans","steps","done","running","failed","pending")},
             "plans":[{"plan_id":p["id"],"plan_hash":p["resume_metadata"]["plan_hash"],
                       "status":p["status"],"remediation":p.get("remediation_origin") is not None,
                       "steps":[{"id":s["id"],"status":s["status"]} for s in p["step_details"]]} for p in plans],
             "acceptance_summary":{k:verification[k] for k in ("required_criteria","criterion_counts",
                     "completed_with_gaps","completed_with_unknown_coverage","expected_files","artifact_records","screenshot_records")},
             "quality":quality,"evidence_state":evidence["state"],"evidence_references":refs,
             "remediation":{"state":registry.get("state","unavailable"),"baselines":baselines,
                            "history_truncated":registry.get("truncated",False)},
             "repository":target[0] if target else None,"branch":target[1] if target else None,
             "coverage":{"max_visible_plans":30,"recent_evidence_limit":100,"remediation_history_limit":30},
             "limitations":["Bounded snapshot, not a complete project inventory.",
                            "Evidence and commit links are references, not fresh verification.",
                            "No file bytes, screenshots, logs or CI results included.",
                            "No independent acceptance execution or delivery authorization."],
             "delivery_authorized":False,"delivery_ready":False,"execution_authorized":False,
             "files_included":False,"ci_reverified":False}
    raw=json.dumps(package,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    if len(raw)>4*1024*1024:raise ValueError("Manifest exceeds size limit")
    return dict(package,manifest_sha256=hashlib.sha256(raw).hexdigest())
