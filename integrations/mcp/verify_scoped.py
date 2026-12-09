"""Actual end-to-end read-only tool calls; retain only commissioning evidence."""
import json,subprocess,sys,time,tempfile,os,asyncio
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from pathlib import Path
from importlib.metadata import version
HERE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
async def verify_gateway(calls):
    root=Path.home()/"Documents/Projects/Dvir-Core"
    revision=subprocess.check_output(["/usr/bin/git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=5).strip()
    canonical=HERE.parents[1]/"shared/dvir_productivity.py"
    if (root/"shared/dvir_productivity.py").read_bytes()!=canonical.read_bytes():raise ValueError("Shared source mismatch")
    counts={}
    for file in ("integrated_mcp.py","mcp_server.py"):
        async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(root/"gateway"/file)])) as (r,w):
            async with ClientSession(r,w) as session:
                await asyncio.wait_for(session.initialize(),20)
                tools=(await asyncio.wait_for(session.list_tools(),20)).tools
                assert {x.name for x in tools}.issuperset({x[0] for x in calls}|{"agent_list"})
                for name,args,field in calls:
                    result=await asyncio.wait_for(session.call_tool(name,args),30)
                    assert not result.isError
                    data=result.structuredContent
                    if data is None:data=json.loads(result.content[0].text)
                    assert isinstance(data,dict) and field in data
                result=await asyncio.wait_for(session.call_tool("agent_list",{}),20)
                assert not result.isError
                counts[file]=len(tools)
    return {"unified_gateway_registered":True,"unified_gateway_catalog_count":counts["integrated_mcp.py"],
            "agent_gateway_catalog_count":counts["mcp_server.py"],"gateway_commit":revision,
            "gateway_verified_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
            "transport":"Authenticated terminal / standalone and unified local stdio"}
def main():
    calls=[("productivity_overview",{},"task_counts"),("productivity_services",{},"services"),
           ("productivity_resources",{},"disk_free_bytes"),("productivity_tool_status",{"rank":1},"rank")]
    results=[]
    for name,args,expected in calls:
        p=subprocess.run([sys.executable,str(HERE/"scoped_call.py")],input=json.dumps({"tool":name,"arguments":args}),
                         text=True,capture_output=True,timeout=40,check=True)
        d=json.loads(p.stdout);assert d["tool_count"]==4 and d["tool"]==name and expected in d["result"]
        value=d["result"][expected]
        if name=="productivity_overview":assert sum(value.values())==71
        elif name=="productivity_services":assert len(value)==5
        elif name=="productivity_resources":assert type(value) is int and value>0
        else:assert value==1
        results.append({"name":name,"status":"read-only-call-passed"})
        print(name,value,flush=True)
    for req in [{"tool":"shell"},{"tool":"productivity_tool_status","arguments":{"rank":True}},{"tool":"productivity_resources","arguments":{"url":"http://external.invalid"}}]:
        p=subprocess.run([sys.executable,str(HERE/"scoped_call.py")],input=json.dumps(req),text=True,capture_output=True,timeout=10)
        assert p.returncode!=0
    data={"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"status":"verified",
          "sdk_version":version("mcp"),"tools":results,"negative_probes":3,
          "transport":"Existing authenticated terminal / separate local stdio adapter",
          "unified_gateway_registered":False,"direct_chatgpt_catalog_registered":False}
    data.update(asyncio.run(verify_gateway(calls)))
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".scoped-mcp-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE/"scoped-mcp.json")
    print(json.dumps(data))
if __name__=="__main__":main()
