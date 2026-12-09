"""Private stdio MCP interface; use the existing authenticated transport."""
from mcp.server.fastmcp import FastMCP
import runtime as r
r.setup()
mcp=FastMCP("Dvir Agent Gateway")
@mcp.tool()
def agent_list()->dict:
    """List pinned external models; ChatGPT remains default."""
    return r.agent_list()
@mcp.tool()
def agent_health()->dict:
    """Check local CLI and subscription authentication without inference."""
    return r.agent_health()
@mcp.tool()
def agent_usage(provider:str)->dict:
    """Read native quota information; unknown means blocked."""
    return r.agent_usage(provider)
@mcp.tool()
def agent_status(task_id:str)->dict:
    """Read a locally recorded task by its gateway UUID."""
    return r.agent_status(task_id)
@mcp.tool()
def agent_prompt(provider:str,prompt:str,reason:str,scope:str,effort:str="xhigh")->dict:
    """Explicit high-complexity consultation on approved public/synthetic text only."""
    return r.agent_prompt(provider,prompt,reason,scope,effort)
@mcp.tool()
def agent_resume(task_id:str,prompt:str,reason:str,effort:str="xhigh")->dict:
    """Resume a gateway-owned task with unchanged provider and scope."""
    return r.agent_resume(task_id,prompt,reason,effort)
@mcp.tool()
def agent_review(provider:str,text:str,reason:str,scope:str,effort:str="xhigh")->dict:
    """Critique approved public/synthetic text using the pinned model."""
    return r.agent_review(provider,text,reason,scope,effort)
if __name__=="__main__":
    mcp.run(transport="stdio")
