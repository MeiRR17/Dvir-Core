"""Explicit, bounded public GitHub Actions metadata inspection."""
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from commit_verification import TARGETS, NoRedirect, MAX_RESPONSE, _LOCK

WORKFLOW_ID=449114922
REQUIRED_JOBS=("evidence (ubuntu-latest)","Evidence browser integration (synthetic only)","evidence (macos-14)")
EXPECTED_STEPS={REQUIRED_JOBS[0]:"Evidence regression tests (synthetic fixtures only)",
                REQUIRED_JOBS[1]:"Chromium capture and gallery regression",
                REQUIRED_JOBS[2]:"Evidence regression tests (synthetic fixtures only)"}

def public_get(repo, path, query=None):
    if repo not in {v[0] for v in TARGETS.values()} or not re.fullmatch(
        r"/actions/(?:workflows/[0-9]+/runs|runs/[0-9]+/(?:attempts/[0-9]+/jobs|artifacts))",path):
        raise ValueError("Unapproved endpoint")
    url="https://api.github.com/repos/"+repo+path
    if query:url+="?"+urllib.parse.urlencode(query)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(url,headers={"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","User-Agent":"Dvir-Workflow-CI-Check"})
    with opener.open(req,timeout=6) as response:
        raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:raise ValueError("Response limit")
        return json.loads(raw)

def positive(value):
    return type(value) is int and value>0

def verify_registered_ci(evidence, run_id, evidence_id):
    for value in (run_id,evidence_id):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",value):
            raise ValueError("Invalid identity")
    result={"run_id":run_id,"evidence_id":evidence_id,"jobs":[],"artifacts":[],
            "execution_authorized":False,"attribution_verified":False,
            "artifacts_reverified":False,"acceptance_criteria_reexecuted":False,
            "commit_ancestry_reverified":False}
    if evidence["state"]!="available":return dict(result,state="ledger_unavailable")
    row=next((e for e in evidence["records"] if e["run_id"]==run_id and e["evidence_id"]==evidence_id),None)
    if not row or row["source"]!="controller" or row["link_state"]!="matched":
        return dict(result,state="not_eligible")
    target=TARGETS.get(row["project"])
    if not target:return dict(result,state="not_approved")
    sha=row.get("commit_sha")
    if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):
        return dict(result,state="no_commit")
    repo,branch=target
    result.update(repository=repo,branch=branch,recorded_commit=sha,workflow_id=WORKFLOW_ID)
    if not _LOCK.acquire(blocking=False):return dict(result,state="busy")
    try:
        try:
            listing=public_get(repo,"/actions/workflows/"+str(WORKFLOW_ID)+"/runs",
                {"head_sha":sha,"branch":branch,"event":"push","per_page":10})
            runs=listing["workflow_runs"]
            eligible=[r for r in runs if r["head_sha"]==sha and r["head_branch"]==branch
                      and r["workflow_id"]==WORKFLOW_ID and r["event"]=="push"
                      and r["head_repository"]["full_name"]==repo
                      and r["repository"]["full_name"]==repo
                      and positive(r["id"]) and positive(r["run_attempt"])]
            if not eligible:return dict(result,state="no_matching_run")
            run=max(eligible,key=lambda r:(r["id"],r["run_attempt"]))
            rid,attempt=run["id"],run["run_attempt"]
            result.update(ci_run_id=rid,run_attempt=attempt,run_status=run["status"],
                          run_conclusion=run["conclusion"],
                          run_listing_truncated=listing["total_count"]>len(runs))
            data=public_get(repo,f"/actions/runs/{rid}/attempts/{attempt}/jobs",{"per_page":100})
            jobs=data["jobs"]
            if data["total_count"]!=len(jobs) or len(jobs)>100:
                return dict(result,state="incomplete_job_listing")
            for name in REQUIRED_JOBS:
                matches=[j for j in jobs if j["name"]==name and j["run_id"]==rid and j["head_sha"]==sha]
                if len(matches)!=1:
                    result["jobs"].append({"name":name,"state":"missing_or_ambiguous"})
                    continue
                j=matches[0]
                steps=[s for s in (j.get("steps") or []) if s["name"]==EXPECTED_STEPS[name]]
                state=("passed" if j["status"]=="completed" and j["conclusion"]=="success" and
                       len(steps)==1 and steps[0]["status"]=="completed" and steps[0]["conclusion"]=="success"
                       else "not_passed" if j["status"]=="completed" else "pending")
                result["jobs"].append({"name":name,"state":state,"status":j["status"],
                                       "conclusion":j["conclusion"]})
            states=[j["state"] for j in result["jobs"]]
            result["state"]=("all_required_passed" if all(s=="passed" for s in states)
                              and run["status"]=="completed" and run["conclusion"]=="success"
                              else "pending" if run["status"]!="completed" else "not_all_required_passed")
            try:
                artifacts=public_get(repo,f"/actions/runs/{rid}/artifacts",{"per_page":30})
                result["artifacts"]=[{"id":a["id"],"name":a["name"],"expired":a["expired"],
                                      "size_in_bytes":a["size_in_bytes"]}
                                     for a in artifacts["artifacts"][:30]]
                result["artifact_listing_truncated"]=artifacts["total_count"]>len(result["artifacts"])
                result["artifact_scope"]="run_only_not_attempt"
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                result["artifact_scope"]="unavailable"
            return result
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return dict(result,state="unavailable")
    finally:
        _LOCK.release()
