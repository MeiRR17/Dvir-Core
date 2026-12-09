"""Fixed synthetic code fixtures; no private project or caller-supplied arguments."""
import asyncio,hashlib,json,os,re,sys,tempfile,time
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
HERE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
SERENA=HERE.parent/"serena/.venv"
FIXTURE="struct DvirCalculator {\n    func doubleValue(_ value: Int) -> Int { value * 2 }\n}\n"
def environment(folder):
    return {"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(folder),"TMPDIR":str(folder),"CI":"true","SERENA_USAGE_REPORTING":"false",
            "UV_OFFLINE":"1","UV_CACHE_DIR":str(folder/"uv-cache"),"PYTHONDONTWRITEBYTECODE":"1"}
async def call(session,name,args,timeout=45):
    result=await asyncio.wait_for(session.call_tool(name,args),timeout)
    text="\n".join(c.text for c in result.content if c.type=="text")
    if result.isError:raise RuntimeError(name+" failed: "+text[:350])
    return text
async def serena(folder):
    repo=folder/"fixture";repo.mkdir()
    src=repo/"Calculator.swift";src.write_text(FIXTURE)
    (repo/"Package.swift").write_text('// swift-tools-version: 5.9\nimport PackageDescription\nlet package = Package(name: "Fixture", targets: [.target(name: "Fixture", path: ".", sources: ["Calculator.swift"])])\n')
    config=repo/".serena";config.mkdir()
    template=SERENA/"lib/python3.12/site-packages/serena/resources/project.template.yml"
    (config/"project.yml").write_text(template.read_text().replace('project_name: "project_name"','project_name: "fixture"').replace('language_servers: ["python"]','language_servers: ["swift"]').replace('read_only: false','read_only: true'))
    context=folder/"fixed.yml"
    context.write_text("description: Fixed synthetic symbol inspection\nprompt: Inspect fixture symbols only.\nfixed_tools: [get_symbols_overview, find_symbol]\nsingle_project: true\n")
    env=environment(folder)
    args=["start-mcp-server","--project",str(repo),"--transport","stdio","--context",str(context),
          "--mode","planning","--mode","no-memories","--agent-interface","tools","--enable-web-dashboard","false",
          "--enable-gui-log-window","false","--tool-timeout","40","--log-level","WARNING"]
    before=hashlib.sha256(src.read_bytes()).hexdigest()
    async with stdio_client(StdioServerParameters(command=str(SERENA/"bin/serena"),args=args,env=env,cwd=str(repo))) as (r,w):
        async with ClientSession(r,w) as s:
            init=await asyncio.wait_for(s.initialize(),25)
            names={t.name for t in (await s.list_tools()).tools}
            if names!={"get_symbols_overview","find_symbol"}:raise RuntimeError("Unexpected catalog: "+str(sorted(names)))
            overview=await call(s,"get_symbols_overview",{"relative_path":"Calculator.swift","depth":1,"max_answer_chars":4000})
            if "DvirCalculator" not in overview:raise RuntimeError("Fixture symbol not found: "+overview[:300])
            match=await call(s,"find_symbol",{"relative_path":"Calculator.swift","name_path_pattern":"DvirCalculator","include_body":False,"max_answer_chars":4000})
            if "DvirCalculator" not in match:raise RuntimeError("Symbol search did not match")
    assert before==hashlib.sha256(src.read_bytes()).hexdigest()
    return {"name":"Serena","status":"functional-test-passed","version":init.serverInfo.version,"tool_count":len(names),
            "fixture":"Swift / installed SourceKit-LSP","symbol_overview":True,"symbol_search":True,"source_unchanged":True,"usage_reporting_disabled":True}
async def repomix(folder):
    repo=folder/"fixture";repo.mkdir()
    (repo/"calculator.py").write_text("def double_value(value: int) -> int:\n    return value * 2\n")
    (repo/".env").write_text("SYNTHETIC_EXCLUDED_VALUE=fixture-only-marker\n")
    (repo/"private.txt").write_text("synthetic-private-marker")
    (repo/".gitignore").write_text(".env\nprivate.txt\n")
    (folder/"outside.txt").write_text("synthetic-outside-marker")
    async with stdio_client(StdioServerParameters(command=str(HERE/"node_modules/.bin/repomix"),
           args=["--mcp","--sandbox",str(repo)],env=environment(folder),cwd=str(repo))) as (r,w):
        async with ClientSession(r,w) as s:
            init=await s.initialize()
            tools=(await s.list_tools()).tools
            text=await call(s,"pack_codebase",{"directory":".","includePatterns":"calculator.py","ignorePatterns":".env,private.txt","style":"json"})
            try:d=json.loads(text)
            except ValueError:raise RuntimeError("Unexpected pack response: "+text[:350])
            # Native response schema may nest the output identifier.
            def find_id(x):
                if isinstance(x,dict):
                    if isinstance(x.get("outputId"),str):return x["outputId"]
                    for v in x.values():
                        ident=find_id(v)
                        if ident:return ident
                if isinstance(x,list):
                    for v in x:
                        ident=find_id(v)
                        if ident:return ident
                return None
            ident=find_id(d)
            if not ident:raise RuntimeError("No output ID: "+text[:350])
            packed=await call(s,"read_repomix_output",{"outputId":ident})
            assert "double_value" in packed and "fixture-only-marker" not in packed and "synthetic-private-marker" not in packed
            denied=await s.call_tool("file_system_read_file",{"path":"../outside.txt"})
            if not denied.isError and not any(re.search(r"denied|outside|invalid|sandbox|traversal|not allowed",c.text,re.I) for c in denied.content if c.type=="text"):
                raise RuntimeError("Out-of-scope path not rejected")
            assert not any("synthetic-outside-marker" in c.text for c in denied.content if c.type=="text")
    return {"name":"Repomix","status":"functional-test-passed","version":init.serverInfo.version,"tool_count":len(tools),
            "fixture":"Synthetic allowlisted Python source","excluded_fixture_files":True,"path_escape_rejected":True}
async def context7(folder):
    # Exact public library ID and generic public documentation query. No API key or user data.
    async with stdio_client(StdioServerParameters(command=str(HERE/"node_modules/.bin/context7-mcp"),
           args=["--transport","stdio"],env=environment(folder),cwd=str(folder))) as (r,w):
        async with ClientSession(r,w) as s:
            init=await s.initialize()
            tools=(await s.list_tools()).tools
            text=await call(s,"query-docs",{"libraryId":"/facebook/react","query":"React useState hook basic usage","language":"JavaScript"},timeout=30)
            if len(text)<100 or "useState" not in text or re.search(r"API key required|rate limit exceeded|unauthorized|quota exceeded",text,re.I):
                raise RuntimeError("Public documentation not verified: "+text[:250])
    return {"name":"Context7","status":"functional-test-passed","version":init.serverInfo.version,"tool_count":len(tools),
            "fixture":"Generic public React useState documentation","public_docs_only":True}
async def main():
    results=[]
    for name,fn in [("Serena",serena),("Repomix",repomix),("Context7",context7)]:
        with tempfile.TemporaryDirectory(prefix="dvir-code-",dir="/tmp") as d:
            try:result=await fn(Path(d))
            except Exception as e:
                # Record failure explicitly rather than leaking source or arbitrary tool output.
                result={"name":name,"status":"probe-failed","detail":type(e).__name__}
                print(name,"failure:",str(e)[:800],file=sys.stderr,flush=True)
            results.append(result);print(json.dumps(result),flush=True)
    data={"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"adapters":results,
          "scope":"Synthetic isolated fixtures and generic public documentation only","raw_gateway_forwarding":False}
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".code-acceptance-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE/"code-acceptance.json")
    if any(r["status"]!="functional-test-passed" for r in results):raise SystemExit(1)
if __name__=="__main__":asyncio.run(main())
