"""Controller-only artifact verification on POSIX. Root must be trusted."""
import hashlib
import os
import stat
import json
import pathlib
import re
import sqlite3
from contextlib import closing
from evidence import validate_record

MAX_RECHECK_BYTES=20*1024*1024

def private_descriptor(fd):
    info=os.fstat(fd)
    if info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise PermissionError("Artifact archive must be owner-only")
    return info

def verify_artifact(root, record, *, private=False):
    validate_record(record)
    a = record["artifact"]
    parts = a["path"].split("/")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open(root, flags)
    try:
        if private:private_descriptor(fd)
        for part in parts[:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            if private:private_descriptor(fd)
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            before = private_descriptor(file_fd) if private else os.fstat(file_fd)
            if private and before.st_nlink!=1:
                raise PermissionError("Linked artifact rejected")
            if not stat.S_ISREG(before.st_mode) or before.st_size != a["byte_length"]:
                return False
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                block = os.read(file_fd, min(remaining, 65536))
                if not block:
                    return False
                digest.update(block)
                remaining -= len(block)
            if os.read(file_fd, 1):
                return False
            after = os.fstat(file_fd)
            return (before.st_size, before.st_mtime_ns, before.st_ctime_ns) == (after.st_size, after.st_mtime_ns, after.st_ctime_ns) and digest.hexdigest() == a["sha256"]
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)

def recheck_registered_artifact(database, root, run_id, evidence_id):
    """Bounded, metadata-only verification of an exact controller evidence record."""
    for value in (run_id,evidence_id):
        if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",value):
            raise ValueError("Invalid evidence identity")
    uri=pathlib.Path(database).absolute().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True,timeout=2)) as db:
        row=db.execute("SELECT payload FROM evidence WHERE run_id=? AND evidence_id=?",
                       (run_id,evidence_id)).fetchone()
    if not row:
        raise FileNotFoundError("Evidence not found")
    record=validate_record(json.loads(row[0]))
    if record["run_id"]!=run_id or record["evidence_id"]!=evidence_id or record["source"]!="controller":
        raise ValueError("Evidence identity or source mismatch")
    artifact=record.get("artifact")
    result={"run_id":run_id,"evidence_id":evidence_id,"recorded_commit":record.get("commit_sha"),
            "commit_reverified":False,"acceptance_criteria_reexecuted":False,
            "execution_authorized":False,"attribution_verified":False}
    if artifact is None:
        return dict(result,state="no_artifact")
    result["recorded_byte_length"]=artifact["byte_length"]
    if artifact["byte_length"]>MAX_RECHECK_BYTES:
        return dict(result,state="size_limit")
    try:
        matches=verify_artifact(root,record,private=True)
        return dict(result,state="digest_matches" if matches else "integrity_mismatch")
    except FileNotFoundError:
        return dict(result,state="missing")
    except (OSError,ValueError):
        return dict(result,state="unavailable_or_unsafe")
