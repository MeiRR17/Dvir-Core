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

def qualify(receipt, run_check):
    """Run each gate through an operator-owned isolated runner, not repository instructions.
    Runner contract: callable(name, exact_head) -> actual process exit code.
    The caller owns sandbox enforcement and independent evidence retention.
    """
    names = ("build","unit","contract","security","rollback")
    codes = {}
    for name in names:
        code = run_check(name, receipt["head"])
        if type(code) is not int:
            raise ValueError("runner returned no actual exit code")
        codes[name] = code
        if code != 0:
            raise ValueError("qualification failed: "+name)
    return review_plan(receipt, codes, expected_head=receipt["head"])

def publish_draft(repo, review, *, destination, base_branch, expected_base, approved=False, command=None):
    """Separate authorized publisher; run only in trusted clean publishing clone.
    Never runs tests or untrusted source. Exact repo/base/head and private visibility checked.
    command injection is for test fixtures only; production uses subprocess argv.
    """
    if approved is not True or review.get("status") != "review_candidate" or review.get("draft_pr_only") is not True or review.get("merge") is not False:
        raise ValueError("review and publication approval required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",destination) or not SHA.fullmatch(expected_base):
        raise ValueError("exact destination/base required")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,100}",base_branch):
        raise ValueError("invalid base branch")
    head = review["head"]
    branch = review["branch"]
    if not SHA.fullmatch(head) or not re.fullmatch(r"upstream-review/[0-9a-f]{16}",branch):
        raise ValueError("invalid review branch")
    if command is None:
        def command(args):
            return subprocess.run(args,check=True,capture_output=True,text=True,timeout=120).stdout.strip()
    def g(*args):
        return command(["git","-c","core.hooksPath=/dev/null","-C",str(repo),*args])
    import json
    remote = "https://github.com/"+destination+".git"
    metadata = json.loads(command(["gh","repo","view",destination,"--json","nameWithOwner,visibility"]))
    if metadata.get("nameWithOwner","").casefold()!=destination.casefold() or metadata.get("visibility")!="PRIVATE":
        raise ValueError("approved private destination required")
    if g("remote","get-url","origin")!=remote or g("remote","get-url","--push","origin")!=remote:
        raise ValueError("origin mismatch")
    if g("rev-parse","refs/heads/"+branch)!=head:
        raise ValueError("review head changed")
    ref = "refs/heads/"+base_branch
    if g("ls-remote","--refs",remote,ref)!=expected_base+"\t"+ref:
        raise ValueError("destination base changed")
    # No force; no default-branch update. Existing branch/PR conflicts require reconciliation.
    g("push",remote,head+":refs/heads/"+branch)
    url = command(["gh","pr","create","--repo",destination,"--base",base_branch,"--head",branch,"--draft","--title","Review upstream "+head[:12],"--body","Qualified review candidate; no automatic merge. Verify independent evidence and rollback before approval."])
    return {"status":"draft_pr_created","url":url,"head":head,"merge":False}
