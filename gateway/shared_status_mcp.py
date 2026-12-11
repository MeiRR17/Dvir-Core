"""Local stdio MCP for shared project-status metadata. No execution or file export."""
import json, sys, urllib.request
from project_briefs import briefs
MAX=8*1024*1024
TOOLS=[{"name":"project_status","description":"Read the same bounded local project briefs as Dvir Workflow. Optional exact project name. No authorization to execute.","inputSchema":{"type":"object","properties":{"project":{"type":"string"}},"additionalProperties":False}}]
def get_status(args):
    if not isinstance(args,dict) or set(args)-{"project"} or ("project" in args and (not isinstance(args["project"],str) or not args["project"] or len(args["project"])>120)):
        raise ValueError("invalid project")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:18766/snapshot",timeout=15) as res:
        if res.geturl()!="http://127.0.0.1:18766/snapshot":raise ValueError("unexpected response")
        raw=res.read(MAX+1)
    if len(raw)>MAX:raise ValueError("snapshot too large")
    result=briefs(json.loads(raw))
    if "project" in args:result["projects"]=[p for p in result["projects"] if p["project"]==args["project"]]
    return result
def respond(req):
    rid=req.get("id")
    if rid is None:return None
    try:
        method=req.get("method")
        if method=="initialize":data={"protocolVersion":req.get("params",{}).get("protocolVersion","2025-03-26"),"capabilities":{"tools":{"listChanged":False}},"serverInfo":{"name":"Dvir Workflow shared status","version":"0.1.0"}}
        elif method=="ping":data={}
        elif method=="tools/list":data={"tools":TOOLS}
        elif method=="tools/call":
            params=req.get("params",{})
            if params.get("name")!="project_status":raise ValueError("unknown tool")
            status=get_status(params.get("arguments",{}))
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
