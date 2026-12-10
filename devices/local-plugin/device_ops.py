"""Local device preflight and bounded checkout diagnostics; no remote listener.

The target ID must match the actual enrolled local device. A successful probe
is not authority for a later remote action or a grant of filesystem access.
"""
import json
import os
import pathlib
import shutil
import subprocess
import uuid


def assert_target(identity, target_id):
    if not isinstance(identity, dict):
        raise ValueError("device not enrolled")
    expected = str(uuid.UUID(target_id))
    actual = str(uuid.UUID(identity["node_id"]))
    if expected != actual:
        raise ValueError("target device mismatch")
    return actual


def checkout_root(base, project):
    if not isinstance(project, str) or not project or project in (".", "..") or any(c in project for c in ("/", "\\", "\x00", ":")):
        raise ValueError("project must be a direct checkout name")
    base = pathlib.Path(base).resolve(strict=True)
    candidate = base / project
    if candidate.is_symlink() or not candidate.is_dir():
        raise ValueError("checkout unavailable or symlinked")
    root = candidate.resolve(strict=True)
    if root.parent != base or not (root / ".git").exists() or (root / ".git").is_symlink():
        raise ValueError("not a direct Git checkout")
    return root


def git_probe(root):
    git = shutil.which("git")
    if not git:
        raise ValueError("Git not installed")
    # Ignore inherited Git overrides and avoid optional index writes.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    def run(*args):
        proc = subprocess.run([git, "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *args], env=env, capture_output=True, text=True, timeout=10, check=True)
        return proc.stdout.strip()
    if pathlib.Path(run("rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("Git checkout root mismatch")
    return {"head": run("rev-parse", "HEAD"), "tracked_changes_present": bool(run("status", "--porcelain=v1", "--untracked-files=no", "--ignore-submodules=all")), "scope": "tracked_metadata_only"}


def diagnose(identity, target_id, base, project):
    node = assert_target(identity, target_id)
    root = checkout_root(base, project)
    return {"node_id": node, "project": project, **git_probe(root), "network_requested": False, "writes_requested": False}
