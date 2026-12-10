#!/usr/bin/env python3
"""Native messaging host for the Dvir workspace project catalog.
Read-only with respect to Chrome. No network, shell, chat text, or launch commands.
Install only with an explicitly verified extension ID in Chrome's allowed_origins.
"""
import json
import os
import re
import struct
import sys
import tempfile
from pathlib import Path

MAX = 256 * 1024
ID = re.compile(r"g-p-[A-Za-z0-9-]{8,120}\Z")
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")

def clean(message):
    if not isinstance(message, dict) or message.get("type") != "publishCatalog":
        raise ValueError("unsupported message")
    rows = message.get("projects")
    if not isinstance(rows, list) or len(rows) > 250:
        raise ValueError("invalid catalog")
    seen, out = set(), []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid row")
        ident = row.get("id")
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in seen:
            raise ValueError("invalid or duplicate project ID")
        url = "https://chatgpt.com/g/" + ident + "/project"
        if row.get("url") != url:
            raise ValueError("project URL mismatch")
        name, repo, count = row.get("label", ""), row.get("repository", ""), row.get("openTabs")
        if not isinstance(name, str) or len(name) > 100 or any(ord(c) < 32 or ord(c) == 127 for c in name):
            raise ValueError("invalid label")
        if not isinstance(repo, str) or (repo and (not REPO.fullmatch(repo) or repo.split("/")[1] in (".", ".."))):
            raise ValueError("invalid repository")
        if type(count) is not int or not 1 <= count <= 10000:
            raise ValueError("invalid tab count")
        seen.add(ident)
        out.append(dict(id=ident, url=url, label=name, repository=repo, openTabs=count))
    return out

def publish(projects, root):
    import time
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        raise ValueError("unsafe catalog directory")
    root.chmod(0o700)
    fd, tmp = tempfile.mkstemp(prefix=".catalog-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "observedAt": int(time.time()), "projects": projects}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, root / "catalog.json")
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def main():
    raw = sys.stdin.buffer.read(4)
    if len(raw) != 4:
        return
    n, = struct.unpack("=I", raw)
    if not 0 < n <= MAX:
        return
    raw = sys.stdin.buffer.read(n)
    if len(raw) != n:
        return
    try:
        rows = clean(json.loads(raw))
        publish(rows, Path.home() / ".local/share/dvir-workspaces")
        result = {"ok": True, "count": len(rows)}
    except (ValueError, OSError, TypeError, UnicodeError):
        result = {"ok": False, "error": "catalog rejected"}
    data = json.dumps(result).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(data)) + data)
    sys.stdout.buffer.flush()

if __name__ == "__main__":
    main()
