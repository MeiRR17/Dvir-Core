"""Local-only macOS maintenance. No sudo, credentials, or security bypass."""
import argparse
import datetime
import json
import os
import pathlib
import plistlib
import subprocess
import sys
import uuid

APPS = {"rectangle": "Rectangle", "alt-tab": "AltTab", "dockdoor": "DockDoor"}
BREW = "/opt/homebrew/bin/brew"
DOMAIN = "com.knollsoft.Rectangle"
KEYS = {"tileActiveApp": (5, 786432), "tileAll": (5, 917504),
        "tileRows": (15, 917504), "tileColumns": (8, 917504),
        "tileRowsMaxWindows": 4, "tileColumnsMaxWindows": 4}
PANES = {"security": "com.apple.settings.PrivacySecurity.extension",
         "accessibility": "com.apple.preference.security?Privacy_Accessibility"}
ROOT = pathlib.Path.home() / "Library/Application Support/Dvir-Core/maintenance"

def run(*args, timeout=30):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, "HOMEBREW_NO_AUTO_UPDATE": "1"})
    return {"exit": p.returncode, "output": (p.stdout + p.stderr).strip()}

def require(result):
    if result["exit"]:
        raise RuntimeError(result["output"][:1500])
    return result

def app_path(package):
    return "/Applications/" + APPS[package] + ".app"

def verify(package):
    path = app_path(package)
    return {"installed": os.path.isdir(path),
            "signature": run("/usr/bin/codesign", "--verify", "--deep", "--strict", path),
            "gatekeeper": run("/usr/sbin/spctl", "--assess", "--type", "execute", "--verbose=2", path)}

def audit(action, target, success):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(ROOT, 0o700)
    fd = os.open(ROOT / "audit.jsonl", os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write(json.dumps({"at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            "action": action, "target": target, "success": success}) + "\n")

def status():
    return {"os": run("/usr/bin/sw_vers"), "brew": run(BREW, "--version"),
            "apps": {p: os.path.isdir(app_path(p)) for p in APPS},
            "protected_permissions": "manual approval if required"}

def install(package):
    require(run(BREW, "install", "--cask", package, timeout=900))
    result = verify(package)
    require(result["signature"])
    require(result["gatekeeper"])
    return result

def launch(package):
    result = verify(package)
    require(result["signature"])
    require(result["gatekeeper"])
    return require(run("/usr/bin/open", "-a", app_path(package)))

def preferences():
    p = subprocess.run(["/usr/bin/defaults", "export", DOMAIN, "-"], capture_output=True, timeout=10)
    if p.returncode:
        # Only proceed if the domain is absent, not if an existing export failed.
        q = run("/usr/bin/defaults", "read", DOMAIN)
        if q["exit"] and "does not exist" in q["output"]:
            return {}
        raise RuntimeError("Unable to read Rectangle preferences safely")
    return plistlib.loads(p.stdout)

def write_key(key, value):
    if isinstance(value, int) and not isinstance(value, bool):
        require(run("/usr/bin/defaults", "write", DOMAIN, key, "-int", str(value)))
    elif isinstance(value, dict):
        require(run("/usr/bin/defaults", "write", DOMAIN, key, "-dict",
                    "keyCode", "-float", str(value["keyCode"]),
                    "modifierFlags", "-float", str(value["modifierFlags"])))
    else:
        raise ValueError("Unsupported preference type")

def snapshot():
    prefs = preferences()
    data = {k: prefs[k] for k in KEYS if k in prefs}
    # Validate rollback support before changing anything.
    for k, v in data.items():
        if isinstance(KEYS[k], tuple):
            if not isinstance(v, dict) or set(v) != {"keyCode", "modifierFlags"} or any(not isinstance(x, (int,float)) for x in v.values()):
                raise ValueError("Unexpected shortcut format: " + k)
        elif type(v) is not int:
            raise ValueError("Unexpected preference format: " + k)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    sid = uuid.uuid4().hex
    fd = os.open(ROOT / (sid + ".plist"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        plistlib.dump(data, f)
    return sid

def restore(sid):
    if uuid.UUID(hex=sid).hex != sid:
        raise ValueError("Invalid snapshot ID")
    with open(ROOT / (sid + ".plist"), "rb") as f:
        data = plistlib.load(f)
    if not set(data).issubset(KEYS):
        raise ValueError("Unexpected snapshot keys")
    current = preferences()
    for k in KEYS:
        if k in data:
            write_key(k, data[k])
        elif k in current:
            require(run("/usr/bin/defaults", "delete", DOMAIN, k))
    return {"restored": sid, "restart_rectangle_to_apply": True}

def configure():
    sid = snapshot()
    try:
        for k, v in KEYS.items():
            write_key(k, {"keyCode": v[0], "modifierFlags": v[1]} if isinstance(v, tuple) else v)
    except Exception:
        restore(sid)
        raise
    return {"snapshot": sid, "preferences": preferences_subset(), "restart_rectangle_to_apply": True}

def preferences_subset():
    p = preferences()
    return {k: p[k] for k in KEYS if k in p}

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("status", "rectangle-configure", "rectangle-preferences"):
        sub.add_parser(name)
    for name in ("install", "verify", "launch"):
        sub.add_parser(name).add_argument("package", choices=APPS)
    sub.add_parser("permissions").add_argument("pane", choices=PANES)
    sub.add_parser("rectangle-rollback").add_argument("snapshot")
    a = parser.parse_args()
    target = getattr(a, "package", getattr(a, "pane", None))
    try:
        if a.action == "status": result = status()
        elif a.action == "install": result = install(target)
        elif a.action == "verify": result = verify(target)
        elif a.action == "launch": result = launch(target)
        elif a.action == "permissions": result = require(run("/usr/bin/open", "x-apple.systempreferences:" + PANES[target]))
        elif a.action == "rectangle-configure": result = configure()
        elif a.action == "rectangle-preferences": result = preferences_subset()
        else: result = restore(a.snapshot)
        audit(a.action, target, True)
        print(json.dumps(result, indent=2))
    except Exception as e:
        audit(a.action, target, False)
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())

