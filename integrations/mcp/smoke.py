"""Probe pinned local MCP servers over stdio using an isolated synthetic fixture."""
import json,os,queue,subprocess,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
STATE=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
BIN=ROOT/"node_modules/.bin"
def probe(name,args,folder):
    env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ("TOKEN","API_KEY","SECRET","PASSWORD"))}
    env.update(CI="1",CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS="1")
    p=subprocess.Popen([str(BIN/name),*args],cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1,start_new_session=True)
    q=queue.Queue()
    def reader():
        for line in p.stdout:
            try:q.put(json.loads(line))
            except ValueError:pass
        q.put(None)
    threading.Thread(target=reader,daemon=True).start()
    def send(method,id=None,params=None):
        message={"jsonrpc":"2.0","method":method,"params":params or {}}
        if id is not None:message["id"]=id
        p.stdin.write(json.dumps(message)+"\n");p.stdin.flush()
    def response(id,seconds=18):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            msg=q.get(timeout=max(.01,deadline-time.monotonic()))
            if msg is None:raise RuntimeError("Server closed")
            if msg.get("id")==id:
                if "error" in msg:raise RuntimeError("MCP request failed")
                return msg["result"]
        raise TimeoutError()
    try:
        send("initialize",1,{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"dvir-local-smoke","version":"1"}})
        init=response(1);send("notifications/initialized")
        send("tools/list",2);tools=response(2)["tools"]
        assert tools
        evidence={"status":"mcp-handshake-passed","detail":str(len(tools))+" tools exposed; no private browser profile or account connected","version":init.get("serverInfo",{}).get("version"),"tools":[x["name"] for x in tools]}
        if name=="playwright-mcp":
            send("tools/call",3,{"name":"browser_navigate","arguments":{"url":"http://127.0.0.1:8766/legacy/"}})
            nav=response(3,35)
            if nav.get("isError"):raise RuntimeError("Browser navigation failed")
            send("tools/call",4,{"name":"browser_snapshot","arguments":{}})
            snap=response(4,20)
            body=json.dumps(snap)
            if not snap.get("isError") and "System overview" in body and "Core systems" in body:
                evidence.update(status="functional-test-passed",detail="Isolated Chrome loaded dashboard and exposed expected UI headings")
            else:raise RuntimeError("Dashboard headings not found")
            send("tools/call",5,{"name":"browser_close","arguments":{}})
            response(5,10)
        return evidence
    finally:
        try:p.stdin.close()
        except OSError:pass
        try:p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            import signal
            try:os.killpg(p.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                p.wait()
def main():
    results={}
    with tempfile.TemporaryDirectory(prefix="dvir-mcp-smoke-") as d:
        for rank,name,args in [(3,"playwright-mcp",["--headless","--isolated","--browser","chrome"]),(7,"chrome-devtools-mcp",["--headless","--isolated","--no-usage-statistics"]),(10,"context7-mcp",["--transport","stdio"]),(20,"repomix",["--mcp","--sandbox",d])]:
            try:r=probe(name,args,d)
            except Exception as e:r={"status":"probe-failed","detail":type(e).__name__,"version":None}
            results[str(rank)]=r
            print(rank,name,json.dumps(r),flush=True)
    STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix="mcp-adoption-",dir=STATE)
    with os.fdopen(fd,"w") as f:json.dump({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"tools":results},f)
    os.replace(path,STATE/"mcp-adoption.json")
if __name__=="__main__":main()

