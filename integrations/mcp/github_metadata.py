"""Fixed public GitHub metadata read through the locally authenticated official CLI.
The trusted project manifest provides the repository; no caller URLs or shell.
No private repository content, token access, writes, or arbitrary CLI forwarding.
"""
import json
import re
import subprocess

REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")

def public_repo_metadata(repository, arguments, *, gh="gh", runner=subprocess.run):
    if type(arguments) is not dict or arguments:
        raise ValueError("no caller arguments accepted")
    if not isinstance(repository, str) or not REPO.fullmatch(repository) or repository.split("/")[1] in {".",".."}:
        raise ValueError("invalid configured repository")
    result = runner([gh, "api", "--hostname", "github.com", "--method", "GET",
                     "repos/" + repository, "--jq",
                     "{visibility, default_branch, archived}"],
                    capture_output=True, text=True, timeout=20, check=False)
    if result.returncode or len(result.stdout) > 8192:
        raise RuntimeError("GitHub metadata read failed")
    data = json.loads(result.stdout)
    if data.get("visibility") != "public":
        raise PermissionError("public repository required")
    branch = data.get("default_branch")
    if not isinstance(branch, str) or not 0 < len(branch) <= 256 or type(data.get("archived")) is not bool:
        raise ValueError("invalid GitHub metadata")
    return {"visibility": "public", "default_branch": branch, "archived": data["archived"]}
