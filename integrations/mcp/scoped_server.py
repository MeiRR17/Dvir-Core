"""Separate local stdio MCP adapter; no network listener or unrestricted forwarding."""
from mcp.server.fastmcp import FastMCP
from scoped_tools import dispatch
from pydantic import StrictInt
mcp=FastMCP("Dvir-Core scoped productivity")
@mcp.tool()
def productivity_overview()->dict:
    """Read roadmap counts, local inventory count and workspace status."""
    return dispatch("productivity_overview",{})
@mcp.tool()
def productivity_services()->dict:
    """Read fixed local service states, with historical HTTP evidence distinguished."""
    return dispatch("productivity_services",{})
@mcp.tool()
def productivity_resources()->dict:
    """Read current disk and latest periodic system-resource sample."""
    return dispatch("productivity_resources",{})
@mcp.tool()
def productivity_tool_status(rank:StrictInt)->dict:
    """Read candidate verification metadata for a fixed registry rank 1 through 50."""
    return dispatch("productivity_tool_status",{"rank":rank})
@mcp.tool()
def capability_catalog()->dict:
    """Read public candidate metadata; no authorization or execution is granted."""
    from capability_registry import catalog_summary
    return catalog_summary()
def build_pilot_server(root, token, *, integrated=False):
    """The existing stdio entrypoint, explicit isolated pilot mode only."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from pydantic import StrictStr
    from pilot_backend import PilotBackend, PRINCIPAL, PROJECT
    from runtime_bridge import RuntimeBridge
    backend = PilotBackend(root, token, integrated=integrated)
    bridge = RuntimeBridge(backend, backend.authorize)
    server = FastMCP("Dvir-Core scoped runtime pilot")

    @server.tool()
    def runtime_submit(workflow_id:StrictStr, workflow_version:StrictStr,
                       definition_digest:StrictStr, input_digest:StrictStr,
                       idempotency_key:StrictStr, goal:StrictStr)->dict:
        """Submit only an exact controller-approved synthetic fixture."""
        return bridge.submit(PRINCIPAL, PROJECT, {
            "workflow_id": workflow_id, "workflow_version": workflow_version,
            "definition_digest": definition_digest, "input_digest": input_digest,
            "idempotency_key": idempotency_key, "inputs":{"goal":goal}})

    @server.tool()
    def runtime_status(run_id:StrictStr)->dict:
        """Read an owned run with a current grant."""
        return bridge.status(PRINCIPAL, PROJECT, run_id)

    @server.tool()
    def runtime_events(run_id:StrictStr, after:StrictInt=0, limit:StrictInt=50)->dict:
        """Replay bounded event pages for an owned run."""
        return bridge.events(PRINCIPAL, PROJECT, run_id, after, limit)

    @server.tool()
    def runtime_artifacts(run_id:StrictStr, after:StrictInt=0, limit:StrictInt=50)->dict:
        """Read bounded artifact receipts for an owned run."""
        return bridge.artifacts(PRINCIPAL, PROJECT, run_id, after, limit)

    @server.tool()
    def runtime_cancel(run_id:StrictStr)->dict:
        """Request cancellation of an owned run; not an emergency-stop interface."""
        return bridge.cancel(PRINCIPAL, PROJECT, run_id)
    return server

if __name__=="__main__":
    import os
    import sys
    if len(sys.argv)==3 and sys.argv[1] in ("--pilot-root","--shared-root"):
        # The trusted local launcher supplies the session secret, not a tool argument.
        token = os.environ.pop("DVIR_PILOT_SESSION_TOKEN", None)
        build_pilot_server(sys.argv[2], token, integrated=sys.argv[1]=="--shared-root").run(transport="stdio")
    elif len(sys.argv)==1:
        mcp.run(transport="stdio")
    else:
        raise SystemExit("invalid scoped server mode")
