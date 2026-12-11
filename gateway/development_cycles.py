"""Compare bounded historical delivery snapshots without inferring causal progress."""
def compare_cycles(older,newer):
    if older["project"]!=newer["project"]:
        raise ValueError("Project mismatch")
    def plans(m):
        result={p["plan_id"]:p for p in m["plans"]}
        if len(result)!=len(m["plans"]):raise ValueError("Duplicate plan")
        return result
    a,b=plans(older),plans(newer)
    shared={k for k in a.keys()&b.keys() if a[k]["plan_hash"]==b[k]["plan_hash"]}
    steps=[]
    for pid in sorted(shared):
        old={s["id"]:s["status"] for s in a[pid]["steps"]}
        new={s["id"]:s["status"] for s in b[pid]["steps"]}
        for sid in sorted(old.keys()|new.keys()):
            if sid not in old or sid not in new:state="step_scope_changed"
            elif old[sid]==new[sid]:state="unchanged"
            else:state="ledger_status_changed"
            steps.append({"plan_id":pid,"step_id":sid,"older":old.get(sid),"newer":new.get(sid),"state":state})
    scope_equal=set(a)==set(b)==shared and all(s["state"]!="step_scope_changed" for s in steps)
    def findings(m):
        quality=m.get("quality")
        if quality is None:return None
        rows=quality["findings"]
        result={(f["code"],f["plan_id"],f["step_id"]):f for f in rows}
        if len(result)!=len(rows):raise ValueError("Duplicate finding")
        return result
    x,y=findings(older),findings(newer)
    gaps=[]
    if x is not None and y is not None:
        for key in sorted(x.keys()|y.keys(),key=lambda k:tuple(v or "" for v in k)):
            old,new=x.get(key),y.get(key)
            if key[1] is not None and key[1] not in shared:state="scope_changed"
            elif old is None:state="newly_observed"
            elif new is None:state="not_observed_in_newer"
            elif (old["count"],old["level"])!=(new["count"],new["level"]):state="observation_changed"
            else:state="unchanged"
            gaps.append({"code":key[0],"plan_id":key[1],"step_id":key[2],"state":state,
                         "older_count":old["count"] if old else None,"newer_count":new["count"] if new else None,
                         "older_level":old["level"] if old else None,"newer_level":new["level"] if new else None})
    evidence_comparable=scope_equal and older["evidence_state"]==newer["evidence_state"]=="available" and older["coverage"]==newer["coverage"]
    metrics=[]
    def metric(name,old,new,comparable):
        numeric=type(old) is int and type(new) is int
        metrics.append({"metric":name,"older":old,"newer":new,"delta":new-old if comparable and numeric else None,
                        "comparable_scope":bool(comparable and numeric)})
    for key in ("plans","steps","done","running","failed","pending"):
        metric(key,older["overview"][key],newer["overview"][key],scope_equal)
    for key in ("required_criteria","completed_with_gaps","artifact_records","screenshot_records"):
        metric(key,older["acceptance_summary"][key],newer["acceptance_summary"][key],evidence_comparable)
    for key in ("verified_record","failed_record","mixed_records","no_decisive_record"):
        metric(key,(older["acceptance_summary"]["criterion_counts"] or {}).get(key),
               (newer["acceptance_summary"]["criterion_counts"] or {}).get(key),evidence_comparable)
    return {"scope_equal":scope_equal,"evidence_scope_comparable":evidence_comparable,
            "newly_visible_plans":sorted(b.keys()-a.keys()),"no_longer_visible_plans":sorted(a.keys()-b.keys()),
            "changed_plan_identities":sorted((a.keys()&b.keys())-shared),
            "metrics":metrics,"steps":steps,"findings":gaps,"quality_available":x is not None and y is not None,
            "coverage_limited":True,"resolution_verified":False,"delivery_authorized":False,
            "progress_causality_verified":False}
