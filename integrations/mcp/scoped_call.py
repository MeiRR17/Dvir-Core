"""Explicit bridge via existing authenticated terminal connector; no new listener."""
import asyncio,json,sys
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
ALLOWED={"productivity_overview","productivity_services","productivity_resources","productivity_tool_status"}
async def main():
    raw=sys.stdin.read(4097)
    if len(raw)>4096:raise ValueError("Request too large")
    request=json.loads(raw)
    if not isinstance(request,dict) or set(request)-{"tool","arguments"} or request.get("tool") not in ALLOWED:raise ValueError("Unknown tool")
    name=request["tool"];args=request.get("arguments",{})
    if not isinstance(args,dict):raise ValueError("Object arguments required")
    if name=="productivity_tool_status":
        if set(args)!={"rank"} or type(args["rank"]) is not int or not 1<=args["rank"]<=50:raise ValueError("Invalid rank")
    elif args:raise ValueError("Unexpected arguments")
    async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(Path(__file__).with_name("scoped_server.py"))])) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            tools=await session.list_tools()
            if {t.name for t in tools.tools}!=ALLOWED:raise RuntimeError("Unexpected tool catalog")
            result=await session.call_tool(name,args)
            if result.isError:raise RuntimeError("Scoped tool failed")
            data=getattr(result,"structuredContent",None)
            if data is None:
                texts=[c.text for c in result.content if c.type=="text"]
                if len(texts)!=1:raise RuntimeError("Unexpected result content")
                data=json.loads(texts[0])
            if not isinstance(data,dict):raise RuntimeError("Expected structured object")
            print(json.dumps({"tool":name,"tool_count":len(tools.tools),"result":data},allow_nan=False))
if __name__=="__main__":asyncio.run(main())
