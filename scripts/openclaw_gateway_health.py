#!/usr/bin/env python3
"""Read-only OpenClaw gateway health adapter."""
import argparse
import json
import subprocess
from pathlib import Path

def health(node, entrypoint):
    if not Path(node).is_absolute() or not Path(entrypoint).is_absolute():
        raise ValueError("Absolute executable paths required")
    try:
        result = subprocess.run(
            [node, entrypoint, "gateway", "health"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        return {"schema_version": 1, "check": "gateway_health",
                "ok": result.returncode == 0, "exit_code": result.returncode}
    except subprocess.TimeoutExpired:
        return {"schema_version": 1, "check": "gateway_health", "ok": False, "error": "timeout"}
    except OSError:
        return {"schema_version": 1, "check": "gateway_health", "ok": False, "error": "execution_failed"}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", required=True)
    parser.add_argument("--entrypoint", required=True)
    args = parser.parse_args()
    result = health(args.node, args.entrypoint)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
