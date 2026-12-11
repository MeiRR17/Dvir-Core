"""Read-only executive summary over current bounded dashboard observations."""
def executive_summary(snapshot):
    quality={p["project"]:p for p in snapshot["quality_gates"]["projects"]}
    verification={p["project"]:p for p in snapshot["project_verification"]["projects"]}
    continuity={p["project"]:p for p in snapshot["continuity"]}
    history=snapshot["delivery_history"]
    deliveries={}
    for item in history.get("records",[]):
        if item["project"] not in deliveries or deliveries[item["project"]]["delivery_id"]<item["delivery_id"]:
            deliveries[item["project"]]=item
    result=[]
    for p in snapshot["project_overview"]:
        name=p["project"]
        q=quality.get(name)
        v=verification.get(name)
        c=continuity.get(name)
        delivery=deliveries.get(name) if history["state"]=="available" else None
        counts=q["counts"] if q else None
        if counts is None:
            priority="unknown"
        elif counts["blocker"]:
            priority="blockers_observed"
        elif counts["gap"]:
            priority="gaps_observed"
        else:
            priority="verification_incomplete"
        result.append({"project":name,"gateway_access":p["gateway_access"],"attention":priority,
                       "steps":p["steps"],"done":p["done"],"running":p["running"],
                       "failed":p["failed"],"completion_percent":p["completion_percent"],
                       "quality_counts":counts,
                       "required_criteria":v["required_criteria"] if v else None,
                       "criterion_counts":v["criterion_counts"] if v else None,
                       "screenshot_records":v["screenshot_records"] if v else None,
                       "artifact_records":v["artifact_records"] if v else None,
                       "next_action":{k:c[k] for k in ("state","plan_id","step_id","ready","running","blocked")} if c else None,
                       "last_delivery":{k:delivery[k] for k in ("delivery_id","saved_at_utc","included_files","omitted_artifacts","sha256")} if delivery else None,
                       "history_state":history["state"],"delivery_reverified":False,
                       "execution_authorized":False,"delivery_authorized":False})
    return {"projects":result,"evidence_state":snapshot["evidence"]["state"],
            "coverage":{"max_visible_plans":30,"recent_evidence_limit":100},
            "delivery_ready":False,"progress_since_delivery_measured":False}
