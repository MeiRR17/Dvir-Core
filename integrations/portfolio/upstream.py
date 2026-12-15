"""Offline-first upgrade preparation in an owner-approved disposable Git clone.
No credentials, automatic fetch, publication, merge, deployment or remote creation.
"""
import re
import subprocess
from pathlib import Path

SHA = re.compile(r"[0-9a-f]{40}")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,100}")

def git(repo, *args):
    result = subprocess.run(["git","-c","core.hooksPath=/dev/null","-C",str(repo),*args], check=True, capture_output=True, text=True, timeout=60)
    return result.stdout.strip()

def discover(repo, pinned):
    """Inspect tags already fetched by the approved mirror operator, not semver guesswork."""
    if not SHA.fullmatch(pinned):
        raise ValueError("full pinned SHA required")
    if git(repo,"rev-parse",pinned+"^{commit}") != pinned:
        raise ValueError("pin must be a commit")
    tags = git(repo,"for-each-ref","--format=%(refname:strip=2)","refs/tags").splitlines()
    return [{"tag":tag,"commit":commit} for tag in tags if TAG.fullmatch(tag)
            for commit in [git(repo,"rev-parse","refs/tags/"+tag+"^{commit}")] if commit != pinned]

def prepare(repo, *, pinned, tag, expected_commit, patches=(), license_paths=(), approved=False):
    """Caller must verify candidate origin, license, sandbox and approval independently.
    Creates a branch only in the disposable clone. On failure retain branch for inspection.
    """
    if approved is not True or not SHA.fullmatch(pinned) or not SHA.fullmatch(expected_commit) or not TAG.fullmatch(tag):
        raise ValueError("explicit approval and exact pins required")
    if not license_paths or any(not re.fullmatch(r"[A-Za-z0-9_./-]+",p) or p.startswith(("/", "-")) or ".." in Path(p).parts for p in license_paths):
        raise ValueError("reviewed license paths required")
    if any(not SHA.fullmatch(p) for p in patches):
        raise ValueError("full patch SHAs required")
    if git(repo,"status","--porcelain"):
        raise ValueError("disposable clone must be clean")
    target = git(repo,"rev-parse","refs/tags/"+tag+"^{commit}")
    if target != expected_commit or target == pinned:
        raise ValueError("tag changed or unchanged pin")
    git(repo,"merge-base","--is-ancestor",pinned,target)
    for path in license_paths:
        if git(repo,"rev-parse",pinned+":"+path) != git(repo,"rev-parse",target+":"+path):
            raise ValueError("license changed; manual review required")
    branch = "upstream-review/"+target[:16]
    git(repo,"switch","-c",branch,target)
    for patch in patches:
        git(repo,"cherry-pick",patch)
    return {"branch":branch,"base_pin":pinned,"upstream_commit":target,"head":git(repo,"rev-parse","HEAD"),"status":"prepared_unqualified","publication":"denied"}

def review_plan(receipt, test_exit_codes, *, expected_head):
    """Pure gate: never execute source-provided tests with publishing credentials."""
    if receipt.get("status") != "prepared_unqualified" or receipt.get("head") != expected_head or not SHA.fullmatch(expected_head):
        raise ValueError("receipt/head mismatch")
    required = {"build","unit","contract","security","rollback"}
    if set(test_exit_codes) != required or any(type(x) is not int or x != 0 for x in test_exit_codes.values()):
        raise ValueError("qualification failed or incomplete")
    return {"branch":receipt["branch"],"head":expected_head,"status":"review_candidate","draft_pr_only":True,"merge":False,"rollback_pin":receipt["base_pin"]}
