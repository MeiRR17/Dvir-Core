"""Legacy stdio catalog: unscoped task/provider methods fail closed.
No authenticated principal/project context exists on this entrypoint.
Use the separately qualified scoped pilot; do not promote legacy execution.
"""
from mcp.server.fastmcp import FastMCP
import runtime as r
mcp=FastMCP("Dvir Agent Gateway")
@mcp.tool()
def agent_list()->dict:
    """List pinned external models; ChatGPT remains default."""
    return r.agent_list()
@mcp.tool()
def agent_health()->dict:
    """Check local CLI and subscription authentication without inference."""
    raise PermissionError("legacy unscoped gateway operation disabled")
@mcp.tool()
def agent_usage(provider:str)->dict:
    """Read native quota information; unknown means blocked."""
    raise PermissionError("legacy unscoped gateway operation disabled")
@mcp.tool()
def agent_status(task_id:str)->dict:
    """Read a locally recorded task by its gateway UUID."""
    raise PermissionError("legacy unscoped gateway operation disabled")
@mcp.tool()
def agent_prompt(provider:str,prompt:str,reason:str,scope:str,effort:str="xhigh")->dict:
    """Explicit high-complexity consultation on approved public/synthetic text only."""
    raise PermissionError("legacy unscoped gateway operation disabled")
@mcp.tool()
def agent_resume(task_id:str,prompt:str,reason:str,effort:str="xhigh")->dict:
    """Resume a gateway-owned task with unchanged provider and scope."""
    raise PermissionError("legacy unscoped gateway operation disabled")
@mcp.tool()
def agent_review(provider:str,text:str,reason:str,scope:str,effort:str="xhigh")->dict:
    """Critique approved public/synthetic text using the pinned model."""
    raise PermissionError("legacy unscoped gateway operation disabled")
if __name__=="__main__":
    mcp.run(transport="stdio")
