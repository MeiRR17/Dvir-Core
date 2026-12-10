"""Call the local Gateway MCP over stdio from the existing authenticated terminal transport.
Arguments are read as JSON from stdin, not placed in process argv.
"""
import asyncio,json,sys,pathlib
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
ALLOWED={"agent_list","agent_health","agent_usage","agent_status","agent_prompt","agent_resume","agent_review","agent_submit","agent_task_status","agent_task_output","agent_cancel","agent_history","plan_create","plan_get","plan_review","plan_approve","plan_next","plan_claim","plan_finish_step","workflow_status","workflow_plan","workflow_audit","context_prepare","workflow_private_plan"}
PRODUCTIVITY={"productivity_overview","productivity_services","productivity_resources","productivity_tool_status"}
ALLOWED |= PRODUCTIVITY
async def main():
    request=json.load(sys.stdin)
    name=request["tool"]
    if name not in ALLOWED:raise ValueError("unknown gateway tool")
    args=request.get("arguments",{})
    if not isinstance(args,dict):raise ValueError("arguments must be object")
    if name in PRODUCTIVITY:
        if name=="productivity_tool_status":
            if set(args)!={"rank"} or type(args["rank"]) is not int or not 1<=args["rank"]<=50:raise ValueError("Invalid rank")
        elif args:raise ValueError("Unexpected arguments")
    p=pathlib.Path(__file__).with_name("mcp_server.py")
    async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(p)])) as (read,write):
        async with ClientSession(read,write) as s:
            await s.initialize()
            r=await s.call_tool(name,args)
            data=getattr(r,"structuredContent",None)
            if data is None:
                texts=[c.text for c in r.content if c.type=="text"]
                try:data=json.loads(texts[0]) if len(texts)==1 else texts
                except ValueError:data=texts
            print(json.dumps({"isError":r.isError,"result":data},ensure_ascii=False))
if __name__=="__main__":asyncio.run(main())
