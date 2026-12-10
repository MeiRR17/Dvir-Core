"""Read only registered local screenshot evidence; never accept a filesystem path from HTTP."""
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import stat
from contextlib import closing
from evidence import validate_record

MAX_BYTES = 20 * 1024 * 1024

def read_screenshot(database, root, run_id, evidence_id):
    for value in (run_id, evidence_id):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
            raise ValueError("invalid identifier")
    uri = pathlib.Path(database).absolute().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        row = db.execute("SELECT payload FROM evidence WHERE run_id=? AND evidence_id=?",
                         (run_id, evidence_id)).fetchone()
    if row is None:
        raise FileNotFoundError("evidence not found")
    record = validate_record(json.loads(row[0]))
    artifact = record.get("artifact", {})
    if (record["run_id"] != run_id or record["evidence_id"] != evidence_id
            or record["source"] != "controller" or record["status"] != "executed"
            or artifact.get("media_type") != "image/png"
            or artifact.get("path") != run_id + "/" + evidence_id + ".png"
            or not 24 <= artifact["byte_length"] <= MAX_BYTES):
        raise ValueError("not a registered screenshot")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root_fd = os.open(root, flags)
    try:
        run_fd = os.open(run_id, flags, dir_fd=root_fd)
        try:
            fd = os.open(evidence_id + ".png", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=run_fd)
            with os.fdopen(fd, "rb") as image:
                before = os.fstat(image.fileno())
                if not stat.S_ISREG(before.st_mode) or before.st_size != artifact["byte_length"]:
                    raise ValueError("artifact size mismatch")
                data = image.read(artifact["byte_length"] + 1)
                after = os.fstat(image.fileno())
                if ((before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                    (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
                    raise ValueError("artifact changed during read")
        finally:
            os.close(run_fd)
    finally:
        os.close(root_fd)
    if (len(data) != artifact["byte_length"] or data[:8] != b"\x89PNG\r\n\x1a\n"
            or hashlib.sha256(data).hexdigest() != artifact["sha256"]):
        raise ValueError("artifact integrity mismatch")
    return data
