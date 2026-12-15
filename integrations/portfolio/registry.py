"""Read-only private registry projection; no network or HTTP listener."""
import json
import os
import re
import stat
from pathlib import Path

DIVISIONS = {"infrastructure", "software", "academia", "research", "knowledge", "data", "creative", "utilities"}
VERIFICATION = {"observed", "documented", "proposed"}
EDGE_TYPES = {"submodule", "service", "data", "artifact", "library", "source_import"}
MAX_BYTES = 8 * 1024 * 1024

def require(ok, message):
    if not ok:
        raise ValueError(message)

def validate(catalog):
    require(isinstance(catalog, dict), "catalog object")
    require(catalog.get("schema_version") == 1 and catalog.get("classification") == "private", "private v1 only")
    rows, edges = catalog.get("projects"), catalog.get("edges")
    require(isinstance(rows, list) and isinstance(edges, list), "arrays required")
    require(type(catalog.get("count")) is int and catalog["count"] == len(rows), "count mismatch")
    seen = set()
    for p in rows:
        require(isinstance(p, dict) and p.get("schema_version") == 1, "manifest version")
        r = p.get("repository", {})
        require(isinstance(r, dict) and isinstance(r.get("id"), str) and re.fullmatch(r"[0-9]+", r["id"]), "repository id")
        ident = p.get("project_id")
        require(ident == "gh:" + r["id"] and ident not in seen, "identity mismatch or duplicate")
        seen.add(ident)
        require(isinstance(r.get("full_name"), str) and re.fullmatch(r"[^/]+/[^/]+", r["full_name"]), "repository reference")
        require(r.get("visibility") in {"public", "private", "internal"}, "visibility")
        require(isinstance(r.get("default_branch"), str) and bool(r["default_branch"]) and type(r.get("archived")) is bool and type(r.get("size_kib")) is int and r["size_kib"] >= 0, "repository metadata")
        require(p.get("division") in DIVISIONS and isinstance(p.get("tags"), list) and all(isinstance(t, str) for t in p["tags"]), "division/tags")
        require(len(p["tags"]) == len(set(p["tags"])), "duplicate tag")
        require(p.get("status") in {"unverified", "active", "paused", "parked"} and p.get("maturity") in {"unknown", "concept", "prototype", "validated", "released"} and "priority" in p and p["priority"] in {None, "P0", "P1", "P2", "P3"}, "lifecycle")
        require(p.get("data_classification") == "private" and p.get("allowed_tools") == [] and p.get("allowed_workers") == [], "read-only scope")
        require(p.get("policy") == {"execution":"deny","external_publication":"approval_required"}, "policy")
        resources = p.get("resources", {})
        require(isinstance(resources, dict) and type(resources.get("additional_spend_limit")) is int and resources["additional_spend_limit"] == 0 and type(resources.get("max_concurrency")) is int and resources["max_concurrency"] >= 1, "resource limits")
        refs = p.get("workflow_refs")
        require(isinstance(refs, list), "workflow list")
        for w in refs:
            require(isinstance(w, dict) and isinstance(w.get("id"), str) and re.fullmatch(r"P(0[1-9]|1[0-4])", w["id"]) and "version" in w and (w["version"] is None or isinstance(w["version"], str)), "workflow reference")
        evidence = p.get("evidence")
        require(isinstance(evidence, list) and all(isinstance(e, dict) and isinstance(e.get("kind"), str) and isinstance(e.get("ref"), str) and e.get("verification") in VERIFICATION for e in evidence), "evidence")
    links = set()
    for e in edges:
        require(isinstance(e, dict) and e.get("from") in seen and e.get("to") in seen and e["from"] != e["to"], "dangling/self edge")
        require(e.get("type") in EDGE_TYPES and e.get("verification") in VERIFICATION and isinstance(e.get("evidence"), str), "edge provenance")
        key = (e["from"], e["to"], e["type"])
        require(key not in links, "duplicate edge")
        links.add(key)
    return catalog

def load_private(path):
    """Caller must supply an approved local path, not a request/user URL."""
    path = Path(path)
    require(path.is_absolute() and not path.is_symlink(), "absolute private file required")
    parent = path.parent.stat()
    require(parent.st_uid == os.getuid() and not parent.st_mode & 0o077, "private directory permissions")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and not s.st_mode & 0o077, "private regular owner-only file required")
        require(s.st_size <= MAX_BYTES, "catalog too large")
        data = f.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, "catalog too large")
    return validate(json.loads(data))

def project_projection(catalog, authorized_ids):
    """Auth layer supplies an explicit set; no default allow, never expose hidden nodes."""
    validate(catalog)
    require(isinstance(authorized_ids, (set, frozenset)), "explicit authorization set")
    selected = [p for p in catalog["projects"] if p["project_id"] in authorized_ids]
    visible = {p["project_id"] for p in selected}
    return {"schema_version":1, "classification":"private", "count":len(selected),
            "observed_date":catalog.get("observed_date"),
            "projects":[{k:p[k] for k in ("project_id","repository","division","tags","status","maturity","priority","workflow_refs")} for p in selected],
            "edges":[{k:e[k] for k in ("from","to","type","verification")} for e in catalog["edges"] if e["from"] in visible and e["to"] in visible]}

def from_apex(client, owner):
    """Reuse Apex GitHubClient.repositories(); no second pagination/token implementation."""
    require(isinstance(owner, str) and bool(owner), "explicit owner")
    rows = client.repositories()
    require(isinstance(rows, list), "Apex response")
    filtered = [r for r in rows if isinstance(r, dict) and isinstance(r.get("full_name"), str) and r["full_name"].split("/")[0].casefold() == owner.casefold()]
    require(all(type(r.get("id")) is int for r in filtered), "stable IDs required")
    require(len({r["id"] for r in filtered}) == len(filtered), "duplicate Apex IDs")
    return filtered

def corpora_links(historical):
    """Return historical collection references only; never read corpus content."""
    require(historical.get("schema_version") == 1 and isinstance(historical.get("repositories"), list), "historical catalog")
    return {r["name"]: list(r["collections"]) for r in historical["repositories"] if r.get("collections")}
