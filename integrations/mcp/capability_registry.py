"""A4 catalog and capability intersection. No network listener or credential access.
All grants and bindings are constructed by the trusted Core controller, never MCP arguments.
Candidate catalog is descriptive: it cannot enable execution.
"""
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, FrozenSet, Mapping

CATALOG = Path(__file__).with_name("capability_registry.json")
ID = re.compile(r"[a-z][a-z0-9_.-]{0,127}\Z")
STATUSES = {"candidate","historical","failed","blocked","connector_read","connector_and_cli_read","live_read"}

def load_catalog():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError("unsupported capability registry")
    entries = data["integrations"]
    ids, capabilities = set(), set()
    for row in entries:
        if not ID.fullmatch(row["id"]) or not ID.fullmatch(row["capability"]):
            raise ValueError("invalid catalog identifier")
        if row["id"] in ids or row["capability"] in capabilities:
            raise ValueError("duplicate catalog identifier")
        if row["priority"] not in {"P0","P1","P2","P3"} or row["verification"]["status"] not in STATUSES or row["enabled"] is not False:
            raise ValueError("invalid candidate catalog")
        ids.add(row["id"]); capabilities.add(row["capability"])
    return data

def catalog_summary():
    data = load_catalog()
    return {"schema_version": 1, "as_of": data["as_of"],
            "count": len(data["integrations"]),
            "integrations": [{"id": r["id"], "capability": r["capability"],
                "priority": r["priority"], "status": r["verification"]["status"],
                "enabled": False} for r in data["integrations"]]}

@dataclass(frozen=True)
class Grant:
    principal: str
    project: str
    task: str
    allowed: FrozenSet[str]
    expires_at: float

@dataclass(frozen=True)
class Binding:
    capability: str
    invoke: Callable
    # A trusted runtime qualification record, not a registry status or model input.
    qualified_until: float
    project: str

class Router:
    def __init__(self, resolve_grant: Callable, bindings: Mapping[str, Binding], clock=time.time):
        self._resolve = resolve_grant
        self._bindings = dict(bindings)
        self._clock = clock
        self._known = {r["capability"] for r in load_catalog()["integrations"]}

    def _eligible(self, principal, project, task):
        grant = self._resolve(principal, project, task)
        now = self._clock()
        if (not isinstance(grant, Grant) or (grant.principal, grant.project, grant.task) != (principal, project, task)
                or not grant.expires_at > now):
            return {}
        return {name: b for name, b in self._bindings.items()
                if name in self._known and name in grant.allowed and b.capability == name
                and b.project == project and b.qualified_until > now}

    def list_tools(self, principal, project, task):
        return sorted(self._eligible(principal, project, task))

    def invoke(self, principal, project, task, capability, arguments):
        # Re-evaluate current grant and qualification on every invocation.
        # Adapters must recheck authorization atomically before material effects.
        binding = self._eligible(principal, project, task).get(capability)
        if binding is None:
            raise PermissionError("capability unavailable")
        if type(arguments) is not dict:
            raise ValueError("object arguments required")
        return binding.invoke(arguments)
