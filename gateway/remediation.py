"""Deterministic draft remediation plans from server-derived quality findings."""
import hashlib
import json
from plans import validate_plan,digest

BATCH_LIMIT=20
POLICY_VERSION=1
ACTIONS={
"no_visible_plan":"Locate the authoritative plan and confirm its project identity.",
"plan_not_completed":"Inspect the original plan, its review and remaining steps. Do not duplicate existing work.",
"step_not_completed":"Inspect the original step readiness, dependencies and current executor claim.",
"acceptance_coverage_unknown":"Diagnose the unavailable evidence ledger without modifying or recreating it.",
"failed_acceptance_record":"Inspect the recorded failure and propose a scoped correction and retest.",
"conflicting_acceptance_records":"Resolve contradictory records using independently observed evidence.",
"missing_decisive_record":"Locate existing evidence or propose an authorized independent acceptance check.",
"artifact_coverage_unknown":"Diagnose artifact ledger availability without modifying it.",
"no_recent_artifact_record":"Locate existing registered artifacts or propose collecting the missing evidence.",
"expected_file_mapping_unverified":"Compare expected file identities to registered artifacts within authorized scope.",
"full_scope_unverified":"Establish the full authorized plan and evidence scope beyond the bounded dashboard window.",
"independent_acceptance_not_reexecuted":"Propose independent acceptance checks; execute only with separate authorization.",
"delivery_authorization_not_checked":"Review the delivery prerequisites and obtain separate owner authorization if needed.",
"artifact_integrity_not_rechecked":"Recheck registered artifact sizes and hashes within the authorized archive.",
"commit_ci_not_rechecked":"Inspect exact commits and CI metadata only for explicitly permitted repositories."
}
FOUNDATION={"full_scope_unverified","no_visible_plan","acceptance_coverage_unknown","artifact_coverage_unknown"}
FINAL={"independent_acceptance_not_reexecuted","artifact_integrity_not_rechecked","commit_ci_not_rechecked","delivery_authorization_not_checked"}

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def build_remediation(quality, project, offset=0):
    """Preview only; each bounded batch must be reviewed independently."""
    if not isinstance(project,str) or not 1<=len(project)<=120 or type(offset) is not int or offset<0 or offset%BATCH_LIMIT:
        raise ValueError("Invalid selection")
    row=next((p for p in quality["projects"] if p["project"]==project),None)
    if row is None:raise ValueError("Project not visible")
    findings=row["findings"]
    if not findings or offset>=len(findings):raise ValueError("Batch not visible")
    def rank(f):
        code=f["code"]
        return (0 if code in FOUNDATION else 3 if code=="delivery_authorization_not_checked" else 2 if code in FINAL else 1,
                {"blocker":0,"gap":1,"unknown":2}[f["level"]],
                f["plan_id"] or "",f["step_id"] or "",code)
    ordered=sorted(findings,key=rank)
    fingerprint=hashlib.sha256(canonical({"policy":quality["policy_version"],"project":project,
        "coverage":quality["coverage"],"findings":ordered}).encode()).hexdigest()
    batch=ordered[offset:offset+BATCH_LIMIT]
    steps=[]
    links=[]
    for f in batch:
        code=f["code"]
        if code not in ACTIONS:raise ValueError("Unknown finding")
        sid="rem-"+str(offset+len(steps)+1).zfill(4)
        # Sequential dependencies enforce the selected order, not inferred business dependencies.
        deps=[steps[-1]["id"]] if steps else []
        target="Original plan: "+str(f["plan_id"] or "project-level")+"; step: "+str(f["step_id"] or "not specified")+"."
        action=ACTIONS[code]+" "+target+" Re-read the current quality finding before acting. No execution, merge or delivery authority is granted by this draft."
        steps.append({"id":sid,"action":action,"dependencies":deps,
                      "acceptance_tests":["Record the current source finding and exact scope.",
                        "Record an observed resolution or a concrete unresolved blocker; do not claim success without evidence."],
                      "expected_files":[],"rollback":"No changes authorized by this draft. Stop and request separately approved recovery if needed."})
        links.append({"remediation_step_id":sid,**f})
    plan={"goal":"Review and resolve bounded project quality findings for "+project+". Draft only; independent review and authorization required.","steps":steps}
    validate_plan(plan)
    return {"schema_version":1,"policy_version":POLICY_VERSION,"project":project,
            "finding_fingerprint":fingerprint,"plan_hash":digest(plan),"plan":plan,
            "source_findings":links,"offset":offset,"total_findings":len(ordered),
            "next_offset":offset+BATCH_LIMIT if offset+BATCH_LIMIT<len(ordered) else None,
            "requires_review_of_earlier_batches":offset>0,"coverage":quality["coverage"],
            "execution_authorized":False,"delivery_authorized":False,"persisted":False}
