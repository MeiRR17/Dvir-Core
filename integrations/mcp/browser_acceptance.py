"""Fixed isolated browser commissioning. No caller URLs, personal profiles or arbitrary code."""
import asyncio,json,os,re,struct,sys,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
HERE=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
DASH="http://127.0.0.1:8766"
class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/":
            body=b'<!doctype html><html><head><title>Dvir fixture</title></head><body><h1>Browser acceptance fixture</h1><a href="/done">Open result</a></body></html>'
        elif self.path=="/done":
            body=b'<!doctype html><html><head><title>Dvir result</title></head><body><h1>Fixture navigation passed</h1></body></html>'
        else:self.send_error(404);return
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Security-Policy","default-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
def png(path):
    data=path.read_bytes()
    if not 24<=len(data)<=8*1024*1024 or data[:8]!=b"\x89PNG\r\n\x1a\n":raise ValueError("Invalid screenshot")
    w,h=struct.unpack(">II",data[16:24])
    if not 0<w<=3840 or not 0<h<=2160:raise ValueError("Invalid dimensions")
    return {"width":w,"height":h,"bytes":len(data)}
async def call(session,name,args):
    result=await asyncio.wait_for(session.call_tool(name,args),timeout=40)
    if result.isError:
        raise RuntimeError(name+": "+str([c.text[:500] for c in result.content if c.type=="text"]))
    return "\n".join(c.text for c in result.content if c.type=="text")
async def exercise(name,origin,folder):
    pw=name=="playwright-mcp"
    out=folder/"fixture.png"
    args=["--headless","--isolated","--browser","chrome","--allowed-origins",origin+";"+DASH,"--viewport-size","1280x720","--output-dir",str(folder)] if pw else [
          "--headless","--isolated","--no-usage-statistics","--no-performance-crux","--no-page-id-routing",
          "--no-javascript-evaluation","--no-file-navigations","--viewport","1280x720",
          "--allowedUrlPattern",origin+"/*",DASH+"/*"]
    env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","HOME":str(folder),"CI":"1","CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS":"1","TMPDIR":str(folder),"PWTEST_SOCKETS_DIR":str(folder/"sockets")}
    async with stdio_client(StdioServerParameters(command=str(HERE/"node_modules/.bin"/name),args=args,env=env,cwd=str(folder))) as (r,w):
        async with ClientSession(r,w) as s:
            init=await asyncio.wait_for(s.initialize(),timeout=20)
            tools=(await asyncio.wait_for(s.list_tools(),timeout=20)).tools
            async def navigate(url):
                if pw:await call(s,"browser_navigate",{"url":url})
                else:await call(s,"navigate_page",{"type":"url","url":url})
            async def snap():
                return await call(s,"browser_snapshot" if pw else "take_snapshot",{})
            await navigate(origin+"/")
            first=await snap()
            assert "Browser acceptance fixture" in first and "Open result" in first
            if pw:
                await call(s,"browser_click",{"target":"a","element":"Open result"})
            else:
                match=re.search(r"uid=([^\s]+)[^\n]*link[^\n]*Open result",first)
                if not match:raise RuntimeError("Fixture link UID missing")
                await call(s,"click",{"uid":match[1]})
            assert "Fixture navigation passed" in await snap()
            if pw:await call(s,"browser_take_screenshot",{"filename":"fixture.png","type":"png","scale":"css"})
            else:await call(s,"take_screenshot",{"filePath":str(out),"format":"png"})
            capture=png(out)
            await navigate(DASH+"/refine/#/overview")
            for _ in range(12):
                text=await snap()
                if "Core systems" in text and "Overview" in text:break
                await asyncio.sleep(1)
            else:raise RuntimeError("Dashboard headings missing")
            if pw:await call(s,"browser_close",{})
            return {"name":name,"status":"functional-test-passed","version":init.serverInfo.version,
                    "tool_count":len(tools),"fixture_navigation":True,"accessibility_inspection":True,
                    "fixture_screenshot":capture,"dashboard_read_only":True}
async def main():
    server=ThreadingHTTPServer(("127.0.0.1",0),Fixture)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    origin="http://127.0.0.1:"+str(server.server_port)
    results=[]
    try:
        for name in ("playwright-mcp","chrome-devtools-mcp"):
            with tempfile.TemporaryDirectory(prefix="dvir-br-",dir="/tmp") as d:
                result=await exercise(name,origin,Path(d))
                print(json.dumps(result),flush=True);results.append(result)
    finally:server.shutdown();server.server_close()
    data={"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"status":"verified","adapters":results,
          "scope":"Fixed loopback fixture and read-only local dashboard; isolated headless profiles",
          "raw_gateway_forwarding":False}
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".browser-acceptance-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump(data,f)
    os.replace(tmp,STATE/"browser-acceptance.json")
if __name__=="__main__":asyncio.run(main())
