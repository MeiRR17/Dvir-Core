"""Bounded verification report for one exact evidence record and its original step."""
import pathlib
import re
import sqlite3
from datetime import datetime, timezone
import plans
from evidence_artifacts import recheck_registered_artifact
from commit_verification import verify_registered_commit
from ci_verification import verify_registered_ci

def acceptance_observation(spec, rows, available):
    """Classify each exact criterion once; missing coverage is not test failure."""
    if not available:
        return {"state":"unavailable","required":len(spec["acceptance_tests"]),"counts":None}
    counts={"verified_record":0,"failed_record":0,"mixed_records":0,"no_decisive_record":0}
    for criterion in spec["acceptance_tests"]:
        statuses={e["status"] for e in rows if e["acceptance_criterion"]==criterion}
        key=("mixed_records" if {"verified","failed"}<=statuses else "verified_record" if "verified" in statuses
             else "failed_record" if "failed" in statuses else "no_decisive_record")
        counts[key]+=1
    return {"state":"ledger_observed","required":len(spec["acceptance_tests"]),"counts":counts}

def build_report(root, evidence, run_id, evidence_id, *, include_github=False):
    for value in (run_id,evidence_id):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",value):
            raise ValueError("Invalid identity")
    if type(include_github) is not bool:
        raise ValueError("Invalid GitHub consent")
    root=pathlib.Path(root)
    result={"schema_version":1,"run_id":run_id,"evidence_id":evidence_id,
            "execution_authorized":False,"attribution_verified":False,
            "acceptance_criteria_reexecuted":False,"overall_certified":False,
            "coverage_limit":100,"checks":{},"limitations":["Point-in-time observations, not an atomic snapshot",
            "No independent execution or semantic validation of acceptance tests",
            "No proof of model attribution or authorization"]}
    checks=result["checks"]
    row=next((e for e in evidence["records"] if e["run_id"]==run_id and e["evidence_id"]==evidence_id),None)
    if evidence["state"]!="available" or row is None:
        result["state"]="ledger_unavailable" if evidence["state"]!="available" else "not_visible"
        return result
    result.update(project=row["project"],plan_id=row["plan_id"],step_id=row["step_id"],
                  recorded_commit=row.get("commit_sha"),recorded_evidence_status=row["status"])
    checks["linkage"]={"state":row["link_state"],"source":row["source"]}
    checks["acceptance"]={"state":"not_available"}
    if row["link_state"]=="matched":
        try:
            plan=plans.read(root/"plans"/(row["plan_id"]+".json"))
            if plan["project"]!=row["project"]:raise ValueError("Project mismatch")
            spec=next(s for s in plan["plan"]["steps"] if s["id"]==row["step_id"])
            relevant=[e for e in evidence["records"] if e["link_state"]=="matched"
                      and e["project"]==row["project"] and e["plan_id"]==row["plan_id"]
                      and e["step_id"]==row["step_id"] and e["source"]=="controller"]
            checks["acceptance"]=dict(acceptance_observation(spec,relevant,True),
                                      step_status=plan["steps"][spec["id"]]["status"],
                                      plan_hash=plan["plan_hash"])
        except (OSError,ValueError,KeyError,TypeError,AttributeError,StopIteration):
            checks["acceptance"]={"state":"unavailable"}
    if row["source"]!="controller":
        checks["artifact"]={"state":"not_eligible"}
    elif not row["artifact_registered"]:
        checks["artifact"]={"state":"no_artifact"}
    else:
        try:
            checks["artifact"]=recheck_registered_artifact(root/"evidence.sqlite",root/"evidence-artifacts",run_id,evidence_id)
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
            checks["artifact"]={"state":"unavailable"}
    for name,checker in (("commit",verify_registered_commit),("ci",verify_registered_ci)):
        if not include_github:
            checks[name]={"state":"not_requested"}
        else:
            try:
                checks[name]=checker(evidence,run_id,evidence_id)
            except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
                checks[name]={"state":"unavailable"}
    result["state"]="observations_collected"
    result["checked_at_utc"]=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
    return result
