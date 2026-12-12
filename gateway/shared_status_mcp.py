"""Local stdio MCP: shared status and scheduling metadata, never execution grants."""
import json, sys, urllib.request
from project_briefs import briefs
import plans as plan_records
import delegated_work as dw
import re
MAX=8*1024*1024
TOOLS=[{"name":"project_status","description":"Read the same bounded local project briefs as Dvir Workflow. Optional exact project name. No authorization to execute.","inputSchema":{"type":"object","properties":{"project":{"type":"string"}},"additionalProperties":False}}]
TOOLS.extend([
    {"name":"shared_steps","description":"Read bounded pending/running/finished step metadata from the same local dashboard. No plan prose or execution grant.","inputSchema":{"type":"object","properties":{"project":{"type":"string"},"agent":{"type":"string","enum":["chatgpt","codex","claude"]}},"additionalProperties":False}},
    {"name":"assign_shared_step","description":"Update scheduling assignment only, using exact project, plan hash and last seen assignment revision. Does not claim, approve, execute, or authenticate an agent.","inputSchema":{"type":"object","properties":{"project":{"type":"string"},"plan_id":{"type":"string"},"step_id":{"type":"string"},"agent":{"type":["string","null"],"enum":["chatgpt","codex","claude",None]},"expected_revision":{"type":["string","null"]},"expected_plan_hash":{"type":"string"}},"required":["project","plan_id","step_id","agent","expected_revision","expected_plan_hash"],"additionalProperties":False}}
])
TOOLS.extend([
 {"name":"delegated_inbox","description":"List local delegated task metadata; filter by assigned agent.","inputSchema":{"type":"object","properties":{"agent":{"type":"string","enum":["chatgpt","claude","codex"]}},"additionalProperties":False}},
 {"name":"delegated_task","description":"Retrieve explicitly selected task, project root and roadmap paths. Respect native trust, scope and billing policy; not an execution grant.","inputSchema":{"type":"object","properties":{"task_id":{"type":"string"}},"required":["task_id"],"additionalProperties":False}},
 {"name":"delegated_report","description":"Report task receipt, result or blocker using current revision; claims are not verified execution.","inputSchema":{"type":"object","properties":{"task_id":{"type":"string"},"expected_revision":{"type":"string"},"state":{"type":"string","enum":["received","reported","blocked"]},"report":{"type":"string"}},"required":["task_id","expected_revision","state"],"additionalProperties":False}}
])
def read_snapshot():
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:18766/snapshot",timeout=15) as res:
        if res.geturl()!="http://127.0.0.1:18766/snapshot":raise ValueError("unexpected response")
        raw=res.read(MAX+1)
    if len(raw)>MAX:raise ValueError("snapshot too large")
    return json.loads(raw)

def shared_steps(args):
    if not isinstance(args,dict) or set(args)-{"project","agent"}:raise ValueError("invalid filters")
    if "project" in args and (not isinstance(args["project"],str) or not 0<len(args["project"])<=120):raise ValueError("invalid project")
    if "agent" in args and args["agent"] not in ("chatgpt","codex","claude"):raise ValueError("invalid agent")
    rows=[]
    for p in read_snapshot()["plans"]:
        if "project" in args and p["project"]!=args["project"]:continue
        reasons={a["step_id"]:a["reason"] for a in p["next_actions"]}
        for s in p["step_details"]:
            assignment=s.get("assignment") or {}
            if "agent" in args and assignment.get("agent")!=args["agent"]:continue
            rows.append({"project":p["project"],"plan_id":p["id"],"plan_hash":p["resume_metadata"]["plan_hash"],
                         "step_id":s["id"],"status":s["status"],"plan_status":p["status"],
                         "reason":reasons.get(s["id"]),"agent":assignment.get("agent"),
                         "revision":assignment.get("revision")})
    return {"steps":rows[:100],"truncated":len(rows)>100,"coverage":"bounded_local_ledger","execution_authorized":False}

def assign_shared_step(args):
    fields={"project","plan_id","step_id","agent","expected_revision","expected_plan_hash"}
    if not isinstance(args,dict) or set(args)!=fields:raise ValueError("invalid assignment")
    if not isinstance(args["project"],str) or not 0<len(args["project"])<=120:raise ValueError("invalid project")
    if not isinstance(args["plan_id"],str) or not isinstance(args["step_id"],str):raise ValueError("invalid identifiers")
    if not isinstance(args["expected_plan_hash"],str) or not re.fullmatch(r"[0-9a-f]{64}",args["expected_plan_hash"]):raise ValueError("invalid hash")
    plan=plan_records.plan_get(args["plan_id"])
    if plan["project"]!=args["project"]:raise ValueError("project mismatch")
    result=plan_records.assign_step(**{k:v for k,v in args.items() if k!="project"})
    return dict(result,project=args["project"],identity_verified=False)

def get_status(args):
    if not isinstance(args,dict) or set(args)-{"project"} or ("project" in args and (not isinstance(args["project"],str) or not args["project"] or len(args["project"])>120)):
        raise ValueError("invalid project")
    result=briefs(read_snapshot())
    if "project" in args:result["projects"]=[p for p in result["projects"] if p["project"]==args["project"]]
    return result
def respond(req):
    rid=req.get("id")
    if rid is None:return None
    try:
        method=req.get("method")
        if method=="initialize":data={"protocolVersion":req.get("params",{}).get("protocolVersion","2025-03-26"),"capabilities":{"tools":{"listChanged":False}},"serverInfo":{"name":"Dvir Workflow shared status","version":"0.3.0"}}
        elif method=="ping":data={}
        elif method=="tools/list":data={"tools":TOOLS}
        elif method=="tools/call":
            params=req.get("params",{})
            handler={"project_status":get_status,"shared_steps":shared_steps,"assign_shared_step":assign_shared_step,"delegated_inbox":lambda a:dw.inbox(**a),"delegated_task":lambda a:dw.task(**a),"delegated_report":lambda a:dw.transition(**a)}.get(params.get("name"))
            if handler is None:raise ValueError("unknown tool")
            status=handler(params.get("arguments",{}))
            data={"content":[{"type":"text","text":json.dumps(status,ensure_ascii=False)}],"structuredContent":status,"isError":False}
        else:return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":"Unsupported method"}}
        return {"jsonrpc":"2.0","id":rid,"result":data}
    except (ValueError,TypeError,KeyError,OSError,AttributeError):
        return {"jsonrpc":"2.0","id":rid,"error":{"code":-32000,"message":"Shared local status unavailable or invalid request"}}
if __name__=="__main__":
    for line in sys.stdin:
        try:
            response=respond(json.loads(line))
            if response is not None:print(json.dumps(response,ensure_ascii=False),flush=True)
        except (ValueError,TypeError,AttributeError):continue
