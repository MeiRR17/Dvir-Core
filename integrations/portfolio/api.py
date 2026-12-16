"""A0 integration seam: private read-only portfolio, same trusted authorization
callback shape as workflows.api.WorkflowAPI. No HTTP listener, v1 cache or grants.
"""
from pathlib import Path
import re
from .registry import load_private, project_projection

ID = re.compile(r"gh:[0-9]+")
REPOSITORY_FIELDS = ("id","full_name","visibility","default_branch","archived","size_kib")

class CatalogUnavailable(Exception):
    pass

class PortfolioAPI:
    def __init__(self, catalog_path, authorize):
        self.path = Path(catalog_path)
        if not self.path.is_absolute() or not callable(authorize):
            raise ValueError("trusted path and authorizer required")
        self.authorize = authorize

    def _allowed(self, principal, project, operation, target):
        if principal is None:
            return False
        try:
            return self.authorize(principal, project, operation, target) is True
        except Exception:
            return False

    def _projection(self, principal):
        if not self._allowed(principal, None, "portfolio.list", None):
            raise PermissionError("denied")
        try:
            catalog = load_private(self.path)
            allowed = {p["project_id"] for p in catalog["projects"]
                       if self._allowed(principal, p["project_id"], "portfolio.read", None)}
            result = project_projection(catalog, allowed)
            # Explicit nested field allowlist: never pass extra manifest keys.
            for p in result["projects"]:
                p["repository"] = {k:p["repository"][k] for k in REPOSITORY_FIELDS}
                p["workflow_refs"] = [{"id":w["id"],"version":w["version"]} for w in p["workflow_refs"]]
            return result
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            raise CatalogUnavailable("catalog unavailable") from None

    def list(self, principal):
        return self._projection(principal)

    def select(self, principal, project_id):
        # Denied and nonexistent IDs have identical results; no existence oracle.
        if not isinstance(project_id,str) or not ID.fullmatch(project_id):
            raise PermissionError("denied")
        result = self._projection(principal)
        project = next((p for p in result["projects"] if p["project_id"] == project_id), None)
        if project is None or not self._allowed(principal, project_id, "portfolio.read", None):
            raise PermissionError("denied")
        # Recheck both endpoints for detail request (revocation between calls).
        edges = [e for e in result["edges"] if project_id in (e["from"],e["to"])
                 and self._allowed(principal,e["from"],"portfolio.read",None)
                 and self._allowed(principal,e["to"],"portfolio.read",None)]
        return {"schema_version":1,"classification":"private","project":project,"edges":edges,
                "execution_authorized":False}

def response(api, principal, project_id=None):
    """A0 route adapter: invoke only after authenticated principal resolution.
    Returns status, headers, JSON body. Never accept principal/path from query/body.
    """
    headers = {"Cache-Control":"no-store, private","Vary":"Authorization, Cookie",
               "Content-Type":"application/json"}
    try:
        result = api.list(principal) if project_id is None else api.select(principal, project_id)
        return 200,headers,result
    except PermissionError:
        return 403,headers,{"error":"denied"}
    except CatalogUnavailable:
        return 503,headers,{"error":"catalog_unavailable"}
