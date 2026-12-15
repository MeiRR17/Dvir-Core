"""Offline commissioning fixture: never invokes release.apply or live services."""
import argparse
import functools
import http.server
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

import release


def elapsed(start):
    return round((time.monotonic() - start) * 1000, 3)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def verify_preview(root, entries):
    handler = functools.partial(QuietHandler, directory=str(root))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}), release.NoRedirect())
            origin = "http://127.0.0.1:" + str(server.server_port)
            for path, data in entries.items():
                if path == "refine/index.html" or path.startswith("refine/assets/"):
                    with opener.open(origin + "/" + path, timeout=5) as response:
                        actual = response.read(len(data) + 1)
                        if response.status != 200 or actual != data:
                            raise RuntimeError("Preview content mismatch: " + path)
        finally:
            server.shutdown()
            thread.join(timeout=5)


def release_fixture(root, entries):
    old = {"server.py": b"# old fixture\n", "refine/index.html": b"old fixture"}
    for key, value in old.items():
        release.write(root, key, value)
    prior = release.previous(root, entries)
    events = []
    start = time.monotonic()
    def reject():
        verify_preview(root, entries)
        raise RuntimeError("injected readiness failure")
    try:
        release.transaction(root, entries, reject,
                            lambda snapshot: events.append(snapshot),
                            lambda: events.append("recovered"))
    except RuntimeError as exc:
        if str(exc) != "injected readiness failure":
            raise
    else:
        raise AssertionError("Expected injected failure")
    if events != [prior, "recovered"] or release.previous(root, entries) != prior:
        raise AssertionError("Rollback mismatch")
    rollback_ms = elapsed(start)
    start = time.monotonic()
    release.transaction(root, entries, lambda: verify_preview(root, entries),
                        lambda snapshot: None, lambda: None)
    if release.previous(root, entries) != entries:
        raise AssertionError("Published bytes mismatch")
    return {"preview_and_publish_ms": elapsed(start),
            "failed_publish_and_rollback_ms": rollback_ms,
            "file_count": len(entries), "rollback_verified": True,
            "sha256": {k: release.sha(v) for k, v in entries.items()}}


def sqlite_fixture(root):
    # Synthetic schema only: not a proposed shared job contract or live DB.
    database = root / "fixture.db"
    backup = root / "backup.db"
    restored = root / "restored.db"
    start = time.monotonic()
    with sqlite3.connect(database) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise AssertionError("WAL unavailable")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE fixture (id TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.execute("INSERT INTO fixture VALUES (?, ?)", ("one", "committed"))
    # Terminate an isolated subprocess without committing its transaction.
    code = ("import os,sqlite3,sys; "
            "db=sqlite3.connect(sys.argv[1]); "
            "db.execute('BEGIN IMMEDIATE'); "
            "db.execute(\"INSERT INTO fixture VALUES ('two','uncommitted')\"); "
            "os._exit(73)")
    child = subprocess.run([sys.executable, "-c", code, str(database)],
                           timeout=10, check=False)
    if child.returncode != 73:
        raise AssertionError("Crash injection failed")
    expected = [("one", "committed")]
    with sqlite3.connect(database) as db:
        if db.execute("SELECT * FROM fixture ORDER BY id").fetchall() != expected:
            raise AssertionError("Crash recovery mismatch")
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise AssertionError("Source integrity failure")
        with sqlite3.connect(backup) as dest:
            db.backup(dest)
    with sqlite3.connect(backup) as source, sqlite3.connect(restored) as dest:
        source.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise AssertionError("Restore integrity failure")
        if dest.execute("SELECT * FROM fixture ORDER BY id").fetchall() != expected:
            raise AssertionError("Restore rows mismatch")
    return {"crash_backup_restore_ms": elapsed(start),
            "sqlite_version": sqlite3.sqlite_version, "integrity_verified": True,
            "uncommitted_write_absent": True, "restore_verified": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    start = time.monotonic()
    entries = release.manifest(release.REPO)
    manifest_ms = elapsed(start)
    with tempfile.TemporaryDirectory(prefix="dvir-a5-fixture-") as directory:
        root = Path(directory)
        stage = root / "release"
        stage.mkdir(mode=0o700)
        state = root / "state"
        state.mkdir(mode=0o700)
        results = {"scope": "isolated synthetic fixture; not live deployment",
                   "commit": subprocess.check_output(
                       ["git", "rev-parse", "HEAD"], cwd=release.REPO,
                       text=True, timeout=5).strip(),
                   "python": sys.version.split()[0], "manifest_ms": manifest_ms,
                   "release": release_fixture(stage, entries),
                   "sqlite": sqlite_fixture(state)}
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
