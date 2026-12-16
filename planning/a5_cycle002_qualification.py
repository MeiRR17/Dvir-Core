"""A5 qualification harness; exact source checkout, isolated fixture only."""
import argparse
import functools
import http.server
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

PIN = "e9a35dcac650e945e7e45072269c867bd7808bb3"
PWA = ("index.html", "manifest.webmanifest", "sw.js", "icon.svg",
       "icon-192.png", "icon-512.png", "version.json")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    source = args.source.resolve()
    head = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if head != PIN:
        raise RuntimeError("Integration revision mismatch")
    args.output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(source / "planning"))
    import release
    import a5_release_fixture as fixture
    entries = release.manifest(source)
    for name in PWA:
        if "refine/" + name not in entries:
            raise AssertionError("Missing PWA release member: " + name)
    manifest = json.loads(entries["refine/manifest.webmanifest"])
    assert manifest["start_url"] == "/refine/#/command/home"
    assert re.fullmatch("[a-f0-9]{16}", json.loads(entries["refine/version.json"])["version"])
    with tempfile.TemporaryDirectory(prefix="a5-integrated-") as temp:
        root = Path(temp)
        stage = root / "stage"
        stage.mkdir()
        state = root / "state"
        state.mkdir()
        timing = fixture.release_fixture(stage, entries)
        sqlite = fixture.sqlite_fixture(state)
        # Only public compiled UI assets are copied, never backend, state or config.
        preview = args.output / "preview"
        preview.mkdir(exist_ok=False)
        web = {k: v for k, v in entries.items() if k.startswith("refine/")}
        for k, v in web.items():
            release.write(preview, k, v)
        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
        handler = functools.partial(Handler, directory=str(preview))
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01})
            thread.start()
            try:
                origin = "http://127.0.0.1:" + str(server.server_port)
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), release.NoRedirect())
                for key, value in web.items():
                    with opener.open(origin + "/" + key, timeout=5) as response:
                        assert response.status == 200 and response.read(len(value)+1) == value
                # Verify version and SW rollback against synthetic previous bytes.
                prior = {key: b"previous fixture" for key in web}
                for key, value in prior.items():
                    release.write(stage, key, value)
                def reject():
                    raise RuntimeError("fixture readiness failure")
                try:
                    release.transaction(stage, web, reject, lambda _: None, lambda: None)
                except RuntimeError as exc:
                    assert str(exc) == "fixture readiness failure"
                else:
                    raise AssertionError("Failure not injected")
                assert release.previous(stage, web) == prior
                from urllib.error import HTTPError
                for path in ("/api/status", "/server.py", "/state/fixture.db"):
                    try:
                        opener.open(origin + path, timeout=5)
                    except HTTPError as exc:
                        assert exc.code == 404
                    else:
                        raise AssertionError("Non-UI path served")
            finally:
                server.shutdown()
                thread.join(timeout=5)
    evidence = {"integration_commit": head, "scope": "synthetic local runner only",
                "release": timing, "sqlite": sqlite, "pwa_members": sorted(web),
                "pwa_rollback_verified": True, "non_ui_paths_denied": True,
                "real_mobile": "NOT_RUN", "live_runtime": "NOT_RUN"}
    (args.output / "qualification.json").write_text(json.dumps(evidence, indent=2)+"\n")
    print(json.dumps(evidence, sort_keys=True))

if __name__ == "__main__":
    main()
