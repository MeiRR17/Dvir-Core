"""Local owner command: capture a dashboard view for an existing workflow step."""
import argparse
import json
import os
import stat
import uuid
import plans
import runtime
from evidence_store import EvidenceStore
from evidence_screenshots import capture_dashboard

def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("owner-only directory required")
    return path

def capture_step(plan_id, step_id, *, approved_full_dashboard=False):
    """Link a whole-dashboard capture to a known step, without changing its state."""
    if approved_full_dashboard is not True:
        raise PermissionError("explicit whole-dashboard capture approval required")
    if str(uuid.UUID(plan_id)) != plan_id:
        raise ValueError("canonical plan ID required")
    runtime.setup()
    root = private_directory(runtime.ROOT)
    plan = plans.plan_get(plan_id)
    if step_id not in plan["steps"]:
        raise ValueError("unknown plan step")
    archive = private_directory(root / "evidence-artifacts")
    database = root / "evidence.sqlite"
    if database.exists() or database.is_symlink():
        info = database.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("owner-only evidence ledger required")
    record = capture_dashboard(archive, EvidenceStore(database), plan_id, step_id,
                               owner_approved=True, project=plan["project"], plan_id=plan_id)
    return {key: record[key] for key in ("run_id", "project", "plan_id", "step_id",
                                       "evidence_id", "observed_at_utc", "status")}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_id")
    parser.add_argument("step_id")
    parser.add_argument("--approve-full-dashboard", action="store_true",
                        help="Consent to local capture of all visible dashboard metadata, including other projects")
    args = parser.parse_args()
    if not args.approve_full_dashboard:
        parser.error("explicit --approve-full-dashboard required")
    print(json.dumps(capture_step(args.plan_id, args.step_id,
                                  approved_full_dashboard=args.approve_full_dashboard),
                     ensure_ascii=False))

if __name__ == "__main__":
    main()
