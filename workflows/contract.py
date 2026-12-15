"""WorkflowDefinition v1: strict JSON subset, no executable expressions."""
import hashlib
import json
import re

ID = re.compile(r"[a-zA-Z][a-zA-Z0-9_.-]{0,79}\Z")
ACTION = re.compile(r"[a-z][a-z0-9_.-]{0,79}@[1-9][0-9]{0,3}\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def exact(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("invalid object fields")

def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("invalid identifier")

def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("invalid bounded integer")

def validate(d):
    exact(d, ("schema_version", "id", "version", "kind", "inputs", "outputs", "limits", "nodes", "output"))
    if d["schema_version"] != "1.0" or d["kind"] not in ("fixture", "template"):
        raise ValueError("unsupported definition")
    identifier(d["id"])
    if not isinstance(d["version"], str) or not VERSION.fullmatch(d["version"]):
        raise ValueError("invalid version")
    if d["inputs"] != {"goal":{"type":"string","max_length":2000}} or d["outputs"] != {"artifact":{"type":"object"},"sha256":{"type":"string"}}:
        raise ValueError("unsupported input/output contract")
    exact(d["limits"], ("max_parallel", "max_fix_rounds", "timeout_s", "incremental_budget_usd"))
    lim = d["limits"]
    integer(lim["max_parallel"], 1, 1)
    integer(lim["max_fix_rounds"], 0, 2)
    integer(lim["timeout_s"], 1, 900)
    integer(lim["incremental_budget_usd"], 0, 0)
    if not isinstance(d["nodes"], list) or not 1 <= len(d["nodes"]) <= 64:
        raise ValueError("invalid nodes")
    nodes = {}
    for n in d["nodes"]:
        exact(n, ("id", "action", "depends_on", "timeout_s", "max_attempts", "capabilities", "effect", "approval_required", "evidence_required"))
        identifier(n["id"])
        if n["id"] in nodes:
            raise ValueError("duplicate node")
        if not isinstance(n["action"], str) or not ACTION.fullmatch(n["action"]):
            raise ValueError("invalid action")
        integer(n["timeout_s"], 1, lim["timeout_s"])
        integer(n["max_attempts"], 1, 3)
        if type(n["approval_required"]) is not bool or n["evidence_required"] is not True:
            raise ValueError("invalid approval/evidence policy")
        if n["effect"] == "external" and not n["approval_required"]:
            raise ValueError("external action must require approval")
        if n["effect"] not in ("pure", "external"):
            raise ValueError("invalid effect")
        if n["effect"] == "external" and n["max_attempts"] != 1:
            raise ValueError("external retry not qualified")
        for field in ("depends_on", "capabilities"):
            if not isinstance(n[field], list) or len(n[field]) > 64:
                raise ValueError("invalid list")
            for item in n[field]:
                identifier(item)
            if len(n[field]) != len(set(n[field])):
                raise ValueError("duplicate list entry")
        nodes[n["id"]] = n
    identifier(d["output"])
    if d["output"] not in nodes:
        raise ValueError("unknown output")
    for n in nodes.values():
        if any(dep not in nodes for dep in n["depends_on"]):
            raise ValueError("unknown dependency")
    ordered = []
    remaining = set(nodes)
    while remaining:
        ready = sorted(k for k in remaining if set(nodes[k]["depends_on"]) <= set(ordered))
        if not ready:
            raise ValueError("cyclic dependency")
        ordered.extend(ready)
        remaining.difference_update(ready)
    ancestors = set()
    stack = [d["output"]]
    while stack:
        k = stack.pop()
        if k not in ancestors:
            ancestors.add(k)
            stack.extend(nodes[k]["depends_on"])
    if ancestors != set(nodes):
        raise ValueError("output must depend on every node")
    return ordered

def node(id, action, deps=(), timeout=10, attempts=1, capabilities=(), effect="pure"):
    return dict(id=id, action=action, depends_on=list(deps), timeout_s=timeout,
                max_attempts=attempts, capabilities=list(capabilities), effect=effect, approval_required=effect=="external", evidence_required=True)

def definition(id, nodes, kind="template", rounds=2):
    d = dict(schema_version="1.0", id=id, version="1.0.0", kind=kind,
             inputs={"goal":{"type":"string","max_length":2000}}, outputs={"artifact":{"type":"object"},"sha256":{"type":"string"}},
             limits=dict(max_parallel=1, max_fix_rounds=rounds, timeout_s=180,
                         incremental_budget_usd=0), nodes=nodes, output=nodes[-1]["id"])
    validate(d)
    return d
