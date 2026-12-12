"""Deterministic scheduling recommendations; no assignment or execution side effects."""
AGENTS=("chatgpt","claude","codex")

def recommend(plans):
    load={a:0 for a in AGENTS}
    candidates=[]
    for p in plans:
        reasons={a["step_id"]:a["reason"] for a in p["next_actions"]}
        for step in p["step_details"]:
            agent=(step.get("assignment") or {}).get("agent")
            if agent in load and step["status"] in ("pending","running") and p["status"] not in ("completed","blocked"):
                load[agent]+=1
            if step["status"]=="pending" and reasons.get(step["id"])=="ready" and not agent:
                candidates.append((p,step))
    projected=dict(load)
    rows=[]
    selected=set()
    deferred=0
    # Stable ordering; rotate tied agents through the least-loaded choice.
    for p,s in sorted(candidates,key=lambda x:(x[0]["project"],x[0]["id"],x[1]["id"])):
        conflicts=(s.get("coordination") or {}).get("conflicts",[])
        if any(c["status"]=="running" or c["assigned"] or (c["plan_id"],c["step_id"]) in selected for c in conflicts):
            deferred+=1
            continue
        if len(rows)>=100:
            continue
        selected.add((p["id"],s["id"]))
        agent=min(AGENTS,key=lambda a:(projected[a],AGENTS.index(a)))
        projected[agent]+=1
        rows.append({"project":p["project"],"plan_id":p["id"],"step_id":s["id"],
                     "agent":agent,"expected_revision":(s.get("assignment") or {}).get("revision"),
                     "expected_plan_hash":p["resume_metadata"]["plan_hash"]})
    return {"assigned_load":load,"projected_load":projected,"recommendations":rows,
            "ready_unassigned":len(candidates),"conflict_deferred":deferred,"truncated":len(candidates)-deferred>100,
            "execution_authorized":False,"automatic_assignment":False,
            "coverage":"visible_plans_only"}
