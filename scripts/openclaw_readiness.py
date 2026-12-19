#!/usr/bin/env python3
"""Read-only local OpenClaw readiness probe. No installation or credentials."""
import json
import platform
import shutil
import subprocess

def probe(name, args):
    path = shutil.which(name)
    if not path:
        return {"available": False}
    try:
        result = subprocess.run([path, *args], capture_output=True, text=True, timeout=10, check=False)
        return {"available": True, "version_ok": result.returncode == 0,
                "version": result.stdout.strip()[:300] if result.returncode == 0 else None}
    except (OSError, subprocess.TimeoutExpired):
        return {"available": True, "version_ok": False}

def inventory():
    return {"schema_version": 1, "platform": platform.system(),
            "architecture": platform.machine(),
            "tools": {name: probe(name, ["--version"]) for name in
                      ("openclaw", "node", "npm", "ollama", "codex", "claude")}}

if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
