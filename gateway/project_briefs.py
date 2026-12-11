"""Shared deterministic brief: local ledger facts, not model-generated claims."""
def briefs(snapshot):
    continuity={p["project"]:p for p in snapshot["continuity"]}
    quality={p["project"]:p for p in snapshot["quality_gates"]["projects"]}
    result=[]
    for p in snapshot["project_overview"]:
        name=p["project"]
        c=continuity.get(name,{})
        state=c.get("state","unknown")
        next_action={
            "no_visible_plan":"Locate and review the existing project roadmap; import a validated plan.",
            "completed_visible_plans":"Reverify acceptance evidence and compare against the full roadmap.",
            "ready":"Review and execute the identified ready step with the assigned agent.",
            "running":"Check the active step and record actual results.",
            "no_visible_action":"Inspect the plan ledger and resolve missing dependencies."
        }.get(state,"Resolve the recorded prerequisite before proceeding.")
        counts=quality.get(name,{}).get("counts")
        result.append({"project":name,"visible_plans":p["plans"],"steps":p["steps"],"done":p["done"],
            "running":p["running"],"failed":p["failed"],"state":state,
            "plan_id":c.get("plan_id"),"step_id":c.get("step_id"),"next_action":next_action,
            "quality_blockers":counts["blocker"] if counts is not None else None,
            "evidence_state":snapshot["evidence"]["state"],"source":"bounded_local_ledger",
            "model_generated":False,"execution_authorized":False})
    return {"schema_version":1,"projects":result,"coverage":"bounded_local_ledger","execution_authorized":False}
