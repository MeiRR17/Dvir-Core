"""Read-only, conservative project quality gates over bounded observations."""
def quality_gates(verification, plans):
    """Never authorize delivery; distinguish observed gaps from unverified scope."""
    output=[]
    for project in verification["projects"]:
        name=project["project"]
        visible=[p for p in plans if p["project"]==name]
        steps=project["steps"]
        findings=[]
        def add(code,level,count=None,plan_id=None,step_id=None):
            findings.append({"code":code,"level":level,"count":count,
                             "plan_id":plan_id,"step_id":step_id})
        if not visible:
            add("no_visible_plan","unknown")
        for p in visible:
            if p["status"]!="completed":
                add("plan_not_completed","blocker",plan_id=p["id"])
        for s in steps:
            pid,sid=s["plan_id"],s["step_id"]
            def step(code,level,count=None):
                add(code,level,count,pid,sid)
            if s["step_status"]!="done":
                step("step_not_completed","blocker")
            counts=s["acceptance"]["counts"]
            if counts is None:
                step("acceptance_coverage_unknown","unknown")
            else:
                for key,code,level in (
                    ("failed_record","failed_acceptance_record","blocker"),
                    ("mixed_records","conflicting_acceptance_records","blocker"),
                    ("no_decisive_record","missing_decisive_record","gap")):
                    if counts[key]:
                        step(code,level,counts[key])
            if s["expected_files"]:
                if s["artifact_records"] is None:
                    step("artifact_coverage_unknown","unknown")
                elif s["artifact_records"]==0:
                    step("no_recent_artifact_record","gap",s["expected_files"])
                else:
                    step("expected_file_mapping_unverified","unknown",s["expected_files"])
        # A bounded local scan cannot establish complete delivery or current remote verification.
        add("full_scope_unverified","unknown")
        add("independent_acceptance_not_reexecuted","unknown")
        add("delivery_authorization_not_checked","unknown")
        if any(s["expected_files"] or s["artifact_records"] for s in steps):
            add("artifact_integrity_not_rechecked","unknown")
        add("commit_ci_not_rechecked","unknown")
        totals={level:sum(f["level"]==level for f in findings)
                for level in ("blocker","gap","unknown")}
        state=("blocked" if totals["blocker"] else "observed_gaps" if totals["gap"]
               else "verification_incomplete")
        output.append({"project":name,"state":state,"counts":totals,
                       "findings":findings,"delivery_ready":False,
                       "execution_authorized":False})
    return {"policy_version":1,"projects":output,"coverage":verification["coverage"],
            "delivery_authorized":False}
