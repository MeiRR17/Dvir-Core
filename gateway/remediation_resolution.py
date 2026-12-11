"""Read-only post-remediation evidence assessment, not causal or semantic certification."""
import pathlib
from datetime import datetime,timezone
import plans

SUPPORTED={"missing_decisive_record","failed_acceptance_record","conflicting_acceptance_records"}

def stamp(value):
    return datetime.fromisoformat(value.replace("Z","+00:00"))

def criterion_counts(spec,rows,cutoff,now):
    counts={"verified_only":0,"failed_only":0,"mixed":0,"missing":0}
    references=[]
    for criterion in spec["acceptance_tests"]:
        relevant=[e for e in rows if e["acceptance_criterion"]==criterion and
                  cutoff<stamp(e["observed_at_utc"])<=now]
        statuses={e["status"] for e in relevant}
        key=("mixed" if {"verified","failed"}<=statuses else "verified_only" if "verified" in statuses
             else "failed_only" if "failed" in statuses else "missing")
        counts[key]+=1
        for e in relevant:
            if e["status"] in ("verified","failed") and len(references)<10:
                references.append({"run_id":e["run_id"],"evidence_id":e["evidence_id"],
                                   "status":e["status"],"observed_at_utc":e["observed_at_utc"]})
    return {"counts":counts,"required":len(spec["acceptance_tests"]),"references":references}

def assess(root,record,snapshot,link):
    """Require exact plan identities and timestamped observations after recorded completion."""
    result={"project":record["project"],"rows":[],"coverage_limit":100,
            "resolution_verified":False,"attribution_verified":False,
            "acceptance_criteria_reexecuted":False,"execution_authorized":False,
            "delivery_authorized":False,"timestamp_authenticated":False}
    if link["state"]!="linked":
        return dict(result,state="remediation_plan_unavailable")
    if snapshot["evidence"]["state"]!="available":
        return dict(result,state="ledger_unavailable")
    now=datetime.now(timezone.utc)
    root=pathlib.Path(root)
    generated=plans.read(root/"plans"/(link["plan_id"]+".json"))
    if (generated["project"]!=record["project"] or generated["plan_hash"]!=record["plan_hash"] or
        generated.get("remediation_origin")!={"finding_fingerprint":record["finding_fingerprint"],"offset":record["offset"]}):
        raise ValueError("Remediation plan changed")
    rows=[e for e in snapshot["evidence"]["records"] if e["project"]==record["project"] and
          e["source"]=="controller" and e["link_state"]=="matched"]
    visible={p["id"]:p for p in snapshot["plans"] if p["project"]==record["project"]}
    cache={}
    for f in record["source_findings"]:
        sid=f["remediation_step_id"]
        out={"remediation_step_id":sid,"code":f["code"],"plan_id":f["plan_id"],
             "step_id":f["step_id"],"state":"unsupported_finding","resolution_verified":False}
        result["rows"].append(out)
        if f["code"] not in SUPPORTED:continue
        step=generated["steps"].get(sid,{})
        if step.get("status")!="done":
            out["state"]="remediation_not_completed";continue
        pid,original_sid=f["plan_id"],f["step_id"]
        if pid not in visible or visible[pid]["resume_metadata"]["plan_hash"]!=record["original_plan_hashes"].get(pid):
            out["state"]="original_scope_changed";continue
        try:
            if pid not in cache:cache[pid]=plans.read(root/"plans"/(pid+".json"))
            original=cache[pid]
            if original["project"]!=record["project"] or original["plan_hash"]!=record["original_plan_hashes"][pid]:
                raise ValueError("Original identity mismatch")
            spec=next(s for s in original["plan"]["steps"] if s["id"]==original_sid)
            repair_spec=next(s for s in generated["plan"]["steps"] if s["id"]==sid)
            finished=datetime.fromtimestamp(step["finished_at"],timezone.utc)
            baseline=stamp(record["registered_at_utc"])
            if not baseline<=finished<=now:raise ValueError("Invalid completion timestamp")
        except (OSError,ValueError,KeyError,TypeError,AttributeError,StopIteration,OverflowError):
            out["state"]="original_scope_changed";continue
        if original["steps"][original_sid]["status"]!="done":
            out["state"]="original_step_not_completed";continue
        source=criterion_counts(spec,[e for e in rows if e["plan_id"]==pid and e["step_id"]==original_sid],finished,now)
        repair=criterion_counts(repair_spec,[e for e in rows if e["plan_id"]==generated["plan_id"] and e["step_id"]==sid],finished,now)
        out.update(original_acceptance=source,remediation_acceptance=repair,
                   observed_after_utc=finished.isoformat())
        observations=(source,repair)
        if any(x["counts"]["mixed"] or x["counts"]["failed_only"] for x in observations):
            out["state"]="post_completion_conflict_or_failure"
        elif all(x["counts"]["verified_only"]==x["required"] for x in observations):
            out["state"]="post_completion_support"
        else:
            out["state"]="post_completion_coverage_missing"
    return dict(result,state="observations_collected")
