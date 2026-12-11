"""Local commissioning acceptance: bounded observations, never a release approval."""
import argparse
import http.client
import json
import platform
import sys
from contextlib import closing
from datetime import datetime,timezone
import commissioning_preflight
import commissioning_smoke
import workflow_lifecycle as lifecycle

MAX_SNAPSHOT=16*1024*1024
REQUIRED={"projects","plans","evidence","quality_gates","continuity","delivery_history","executive_summary","checked_at"}

def assess_acceptance(*,include_smoke=False):
    checks=[]
    def add(name,state):checks.append({"name":name,"state":state})
    preflight=commissioning_preflight.assess()
    add("local_preflight","passed" if preflight["blocking_checks"]==0 else "blocked")
    add("macos_platform","passed" if sys.platform=="darwin" else "not_macos")
    if include_smoke:
        try:
            smoke=commissioning_smoke.run_smoke()
            add("isolated_end_to_end","passed" if smoke["state"]=="synthetic_smoke_passed" else "failed")
        except Exception:add("isolated_end_to_end","failed")
    else:add("isolated_end_to_end","not_requested")
    try:
        before=lifecycle.request(lifecycle.runtime.ROOT,"status")
        add("managed_instance","passed" if before["state"]=="running" else "not_running")
        if before["state"]=="running":
            health=lifecycle.health()
            add("landing_page","passed" if health.get("dashboard_responding") and health.get("instance")==before.get("instance") else "failed")
            with closing(http.client.HTTPConnection("127.0.0.1",lifecycle.PORT,timeout=15)) as conn:
                conn.request("GET","/snapshot")
                response=conn.getresponse()
                raw=response.read(MAX_SNAPSHOT+1)
                if response.status!=200 or len(raw)>MAX_SNAPSHOT:raise ValueError("Snapshot unavailable")
                data=json.loads(raw)
            after=lifecycle.request(lifecycle.runtime.ROOT,"status")
            add("snapshot_contract","passed" if isinstance(data,dict) and REQUIRED<=data.keys() and before==after else "failed")
            add("evidence_ledger_readable","passed" if data.get("evidence",{}).get("state")=="available" else "not_verified")
            add("delivery_registry_readable","passed" if data.get("delivery_history",{}).get("state")=="available" else "not_verified")
        else:
            for name in ("landing_page","snapshot_contract","evidence_ledger_readable","delivery_registry_readable"):add(name,"not_verified")
    except (OSError,ValueError,KeyError,TypeError,AttributeError,http.client.HTTPException):
        add("managed_endpoint_observation","failed")
    observed=all(c["state"]=="passed" for c in checks)
    return {"schema_version":1,"checked_at_utc":datetime.now(timezone.utc).isoformat(),
            "platform":sys.platform,"architecture":platform.machine(),
            "checks":checks,"local_observations_passed":observed,
            "actual_owner_identity_verified":False,"provider_authentication_verified":False,
            "owner_data_workflow_executed":False,"ci_verified":False,
            "production_ready":False,"merge_authorized":False,"execution_authorized":False,
            "limitations":["Snapshot endpoint may initialize standard runtime directories.",
                           "Ledger readability is not semantic or database integrity validation.",
                           "No raw project data, tokens or paths included in this report.",
                           "A passing local observation is not a release authorization."]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-smoke",action="store_true",help="Also run the isolated synthetic end-to-end test")
    args=parser.parse_args()
    result=assess_acceptance(include_smoke=args.include_smoke)
    print(json.dumps(result,indent=2))
    return 0 if result["local_observations_passed"] else 1

if __name__=="__main__":raise SystemExit(main())
