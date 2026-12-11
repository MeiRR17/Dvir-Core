"""Evidence metadata validation. No filesystem access or execution authority."""
import re
import uuid
from datetime import datetime

STATUSES = frozenset(("planned", "model_reported", "executed", "verified", "failed", "blocked"))
FIELDS = frozenset(("run_id", "step_id", "evidence_id", "observed_at_utc", "source", "claim", "status", "acceptance_criterion"))
ARTIFACT_FIELDS = frozenset(("path", "byte_length", "sha256", "media_type"))

def validate_record(record):
    """Validate structure only; this does not authenticate the observer."""
    if not isinstance(record, dict) or not FIELDS <= record.keys() or record.keys() - FIELDS - {"artifact", "commit_sha", "project", "plan_id"}:
        raise ValueError("invalid evidence fields")
    for key in FIELDS:
        value = record[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 4096:
            raise ValueError("invalid " + key)
    for key in ("run_id", "step_id", "evidence_id"):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", record[key]):
            raise ValueError("invalid identifier")
    if ("project" in record) != ("plan_id" in record):
        raise ValueError("project and plan_id must be supplied together")
    if "project" in record:
        project, plan_id = record["project"], record["plan_id"]
        if not isinstance(project, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", project):
            raise ValueError("invalid project identifier")
        if not isinstance(plan_id, str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", plan_id):
            raise ValueError("invalid plan identifier")
        if str(uuid.UUID(plan_id)) != plan_id:
            raise ValueError("invalid plan identifier")
        if record["source"] != "controller":
            raise ValueError("controller-only plan linkage")
    if record["status"] not in STATUSES:
        raise ValueError("invalid status")
    if record["source"] not in ("planner", "model", "controller"):
        raise ValueError("invalid source")
    if record["status"] in ("executed", "verified") and record["source"] != "controller":
        raise ValueError("controller observation required")
    if not record["observed_at_utc"].endswith("Z"):
        raise ValueError("UTC timestamp required")
    datetime.fromisoformat(record["observed_at_utc"][:-1] + "+00:00")
    if "commit_sha" in record and (not isinstance(record["commit_sha"], str) or not re.fullmatch(r"[0-9a-f]{40}", record["commit_sha"])):
        raise ValueError("invalid commit SHA")
    if "artifact" in record:
        a = record["artifact"]
        if not isinstance(a, dict) or set(a) != ARTIFACT_FIELDS:
            raise ValueError("invalid artifact fields")
        path = a["path"]
        if not isinstance(path, str) or not path or any(c in path for c in ("\\", ":", "\x00")) or any(p in ("", ".", "..") for p in path.split("/")):
            raise ValueError("invalid relative path")
        if type(a["byte_length"]) is not int or a["byte_length"] < 0:
            raise ValueError("invalid artifact length")
        if not isinstance(a["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", a["sha256"]):
            raise ValueError("invalid artifact digest")
        if not isinstance(a["media_type"], str) or not re.fullmatch(r"[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+", a["media_type"]):
            raise ValueError("invalid media type")
    return record
