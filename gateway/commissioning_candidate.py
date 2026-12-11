"""Owner-run candidate verification pinned to a reviewed commit; no deployment."""
import argparse
import json
import pathlib
import subprocess
import sys
from datetime import datetime,timezone
import commissioning_preflight
import commissioning_smoke
from release_manager import ORIGINS, REF, git, valid_sha, CHECKOUT

def check_checkout(repo,commit):
    """Verify source identity, including untracked/ignored files in the gateway tree."""
    valid_sha(commit)
    repo=pathlib.Path(repo).resolve()
    if pathlib.Path(git(repo,"rev-parse","--show-toplevel").decode().strip()).resolve()!=repo:
        raise ValueError("Checkout mismatch")
    if git(repo,"remote","get-url","origin").decode().strip() not in ORIGINS:
        raise ValueError("Unexpected origin")
    if git(repo,"rev-parse","HEAD").decode().strip()!=commit:
        raise ValueError("HEAD mismatch")
    git(repo,"merge-base","--is-ancestor",commit,REF)
    # Ignored files also matter: a stray Python module can change imports.
    # Run with -B in a clean checkout; do not remove local files automatically.
    if git(repo,"status","--porcelain=v1","--untracked-files=all","--ignored=matching","--","gateway"):
        raise ValueError("Gateway tree not clean")
    return True

def candidate_report(repo,commit,*,run_smoke=False):
    checks=[]
    def add(name,state):checks.append({"name":name,"state":state})
    try:
        check_checkout(repo,commit)
        add("exact_local_checkout","passed")
    except (OSError,ValueError,subprocess.SubprocessError):
        add("exact_local_checkout","failed")
        return result(commit,checks)
    preflight=commissioning_preflight.assess()
    add("local_preflight","passed" if not preflight["blocking_checks"] else "blocked")
    if run_smoke and preflight["blocking_checks"]==0:
        try:
            smoke=commissioning_smoke.run_smoke()
            add("isolated_smoke","passed" if smoke["state"]=="synthetic_smoke_passed" else "failed")
            check_checkout(repo,commit)
            add("checkout_unchanged","passed")
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            add("smoke_or_postcheck","failed")
    else:add("isolated_smoke","not_run")
    return result(commit,checks)

def result(commit,checks):
    return {"schema_version":1,"commit":commit,"checked_at_utc":datetime.now(timezone.utc).isoformat(),
            "platform":sys.platform,"checks":checks,
            "local_candidate_checks_passed":bool(checks) and all(c["state"]=="passed" for c in checks),
            "remote_ref_freshness_verified":False,"ci_verified":False,"owner_data_tested":False,
            "installation_performed":False,"production_ready":False,"merge_authorized":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit",type=valid_sha)
    parser.add_argument("--run-smoke",action="store_true")
    args=parser.parse_args()
    report=candidate_report(CHECKOUT,args.commit,run_smoke=args.run_smoke)
    print(json.dumps(report,indent=2))
    return 0 if report["local_candidate_checks_passed"] else 1

if __name__=="__main__":raise SystemExit(main())
