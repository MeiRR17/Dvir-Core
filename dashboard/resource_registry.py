"""Explicit private registry storage; no discovery, authorization or enrollment side effects."""
import json
import os
import tempfile
from pathlib import Path
from resource_intelligence import VERSION,alias

FIELDS={
    "workers":{"id","available","authorized","observed_at","capabilities","data_classes","cpu_busy_percent","memory_free_percent","ram_total_bytes","swap_used_bytes","gpu_busy_percent","gpu_cores","disk_free_bytes","disk_total_bytes","source"},
    "providers":{"id","authorized","auth_mode","plan","observed_at","extra_billing_disabled","billing_observed_at","quota_pool_id","capabilities","data_classes","source"},
    "approvals":{"approved","project","worker","provider","capability","data_class","expires_at","extra_spend_usd"},
}
def validate(registry):
    if not isinstance(registry,dict) or set(registry)!={"schema_version",*FIELDS} or registry["schema_version"]!=VERSION:
        raise ValueError("invalid registry schema")
    for group,fields in FIELDS.items():
        if not isinstance(registry[group],list):raise ValueError("invalid group")
        seen=set()
        for record in registry[group]:
            if not isinstance(record,dict) or set(record)-fields:
                raise ValueError("unsupported registry field")
            if group!="approvals":
                ident=record.get("id")
                if not alias(ident) or ident in seen:raise ValueError("invalid or duplicate resource alias")
                seen.add(ident)
                for k in ("capabilities","data_classes"):
                    if not isinstance(record.get(k),list) or not all(alias(x) for x in record[k]):
                        raise ValueError("invalid capabilities or data classes")
                for k in ("source","plan","auth_mode","quota_pool_id"):
                    if record.get(k) is not None and not alias(record[k]):raise ValueError("invalid metadata alias")
            else:
                for k in ("project","worker","provider","capability","data_class"):
                    if not alias(record.get(k)):raise ValueError("invalid approval scope")
    return registry

def load(path):
    path=Path(path)
    if path.is_symlink():raise ValueError("symlink rejected")
    with path.open() as f:return validate(json.load(f))

def save(path,registry):
    # Trusted Core policy process only; caller is responsible for owner verification.
    validate(registry)
    path=Path(path)
    if path.is_symlink():raise ValueError("symlink rejected")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".registry-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:json.dump(registry,f,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def empty():
    return {"schema_version":VERSION,"workers":[],"providers":[],"approvals":[]}
