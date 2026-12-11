"""Explicit public GitHub commit ancestry check; no credentials or project content."""
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

TARGETS={"Dvir-Core":("MeiRR17/Dvir-Core","feature/agent-gateway-subscription-only")}
MAX_RESPONSE=2*1024*1024
_LOCK=threading.Lock()

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def compare_public(repo, branch, sha):
    if (repo,branch) not in TARGETS.values() or not re.fullmatch(r"[0-9a-f]{40}",sha):
        raise ValueError("Unapproved target")
    url="https://api.github.com/repos/"+repo+"/compare/"+sha+"..."+urllib.parse.quote(branch,safe="")+"?per_page=1"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    request=urllib.request.Request(url,headers={"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","User-Agent":"Dvir-Workflow-Commit-Check"})
    with opener.open(request,timeout=6) as response:
        raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:
            raise ValueError("Response limit")
        return json.loads(raw)

def verify_registered_commit(evidence, run_id, evidence_id):
    """Only recent, matched controller records and explicitly mapped public repo/branch."""
    for value in (run_id,evidence_id):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",value):
            raise ValueError("Invalid identity")
    result={"run_id":run_id,"evidence_id":evidence_id,"commit_reverified":False,
            "execution_authorized":False,"attribution_verified":False,
            "acceptance_criteria_reexecuted":False}
    if evidence["state"]!="available":
        return dict(result,state="ledger_unavailable")
    row=next((e for e in evidence["records"] if e["run_id"]==run_id and e["evidence_id"]==evidence_id),None)
    if not row or row["source"]!="controller" or row["link_state"]!="matched":
        return dict(result,state="not_eligible")
    target=TARGETS.get(row["project"])
    if not target:
        return dict(result,state="not_approved")
    sha=row.get("commit_sha")
    if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):
        return dict(result,state="no_commit")
    repo,branch=target
    result.update(repository=repo,branch=branch,recorded_commit=sha)
    if not _LOCK.acquire(blocking=False):
        return dict(result,state="busy")
    try:
        try:
            d=compare_public(repo,branch,sha)
            base=d["base_commit"]["sha"]
            merge=d["merge_base_commit"]["sha"]
            status=d["status"]
            if base!=sha or not isinstance(merge,str) or not re.fullmatch(r"[0-9a-f]{40}",merge):
                raise ValueError("Unexpected compare identity")
            if status in ("ahead","identical") and merge==sha:
                result.update(state="reachable",commit_reverified=True)
            elif status in ("behind","diverged") and merge!=sha:
                result.update(state="not_reachable")
            else:
                result.update(state="unavailable")
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            result.update(state="unavailable")
        result["checked_at_utc"]=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
        return result
    finally:
        _LOCK.release()
