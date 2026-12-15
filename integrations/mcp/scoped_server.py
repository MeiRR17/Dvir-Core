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
if __name__=="__main__":mcp.run(transport="stdio")
