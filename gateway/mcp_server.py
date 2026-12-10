"""Private stdio MCP interface; use the existing authenticated transport."""
from mcp.server.fastmcp import FastMCP
import runtime as r
import jobs as j
import plans as p
import workflow as w
from pydantic import StrictInt
import productivity as productivity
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
@mcp.tool()
def agent_submit(provider:str,prompt:str,reason:str,scope:str,effort:str="xhigh",resume_task:str|None=None)->dict:
    """Start a bounded consultation and return a persistent task ID immediately."""
    return j.agent_submit(provider,prompt,reason,scope,effort,resume_task)
@mcp.tool()
def agent_task_status(task_id:str)->dict:
    """Check a persistent task and cancellation state."""
    return j.agent_task_status(task_id)
@mcp.tool()
def agent_task_output(task_id:str,offset:int=0)->dict:
    """Read bounded assistant output from a persistent task."""
    return j.agent_task_output(task_id,offset)
@mcp.tool()
def agent_cancel(task_id:str)->dict:
    """Request cancellation of a gateway-owned active task."""
    return j.agent_cancel(task_id)
@mcp.tool()
def agent_history(limit:int=20)->dict:
    """List local task metadata, excluding prompts and output."""
    return j.agent_history(limit)
@mcp.tool()
def plan_create(plan:dict,planner:str,project:str)->dict:
    """Create a validated immutable plan; no execution authorization."""
    return p.plan_create(plan,planner,project)
@mcp.tool()
def plan_get(plan_id:str)->dict:
    """Read plan and execution state."""
    return p.plan_get(plan_id)
@mcp.tool()
def plan_review(plan_id:str,reviewer:str,decision:str,findings:str)->dict:
    """Record independent review; does not run a model."""
    return p.plan_review(plan_id,reviewer,decision,findings)
@mcp.tool()
def plan_approve(plan_id:str,plan_hash:str,authorization:str)->dict:
    """Record trusted controller authorization for the reviewed plan hash. Does not grant action permissions."""
    return p.plan_approve(plan_id,plan_hash,authorization)
@mcp.tool()
def plan_next(plan_id:str)->dict:
    """List dependency-ready approved steps."""
    return p.plan_next(plan_id)
@mcp.tool()
def plan_claim(plan_id:str,step_id:str,executor:str)->dict:
    """Claim a ready step; no command execution."""
    return p.plan_claim(plan_id,step_id,executor)
@mcp.tool()
def plan_finish_step(plan_id:str,step_id:str,outcome:str,evidence:dict)->dict:
    """Record actual test evidence and outcome for a claimed step."""
    return p.plan_finish_step(plan_id,step_id,outcome,evidence)
@mcp.tool()
def workflow_status()->dict:
    """Read gateway readiness and project inventory."""
    return w.workflow_status()
@mcp.tool()
def workflow_plan(project:str,goal:str,context:str,scope:str,effort:str="xhigh")->dict:
    """Explicit escalation: detailed reviewed plan; public/synthetic context only."""
    return w.workflow_plan(project,goal,context,scope,effort)
@mcp.tool()
def workflow_audit(effort:str="high")->dict:
    """Run predefined sandboxed Dvir-Core regression workflow."""
    return w.workflow_audit(effort)
@mcp.tool()
def productivity_overview()->dict:
    """Read aggregate local roadmap and workspace status."""
    return productivity.dispatch("productivity_overview",{})
@mcp.tool()
def productivity_services()->dict:
    """Read fixed local service status."""
    return productivity.dispatch("productivity_services",{})
@mcp.tool()
def productivity_resources()->dict:
    """Read aggregate resource observations."""
    return productivity.dispatch("productivity_resources",{})
@mcp.tool()
def productivity_tool_status(rank:StrictInt)->dict:
    """Read fixed candidate verification status for rank 1–50."""
    return productivity.dispatch("productivity_tool_status",{"rank":rank})
@mcp.tool()
def context_prepare(project:str,goal:str,files:dict[str,str])->dict:
    """Prepare selected project text locally; no external model calls."""
    return w.context_prepare(project,goal,files)
@mcp.tool()
def workflow_private_plan(grant_id:str,digest:str,owner_approval:str,effort:str="xhigh")->dict:
    """Send exact approved context only after actual explicit owner consent."""
    return w.workflow_private_plan(grant_id,digest,owner_approval,effort)
if __name__=="__main__":
    mcp.run(transport="stdio")
