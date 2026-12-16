"""TEST ONLY: localhost bridge into the actual A8, A6, A10 libraries.
Never deploy. Random per-test cookie and CSRF; no production authentication,
provider execution, resource reservation or approval authority is implied.
"""
import argparse, functools, json, os, pathlib, secrets, sys, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"dashboard"),str(ROOT/"integrations/portfolio"),str(ROOT/"gateway")]
from workflows.api import WorkflowAPI
from workflows.contract import digest
from workflows.library import fixture
from workflows.ledger import Ledger
from workflows.runtime import Dispatcher
from resource_intelligence import dashboard_view,VERSION
from registry import project_projection
from test_portfolio import catalog
from a2_runtime_adapter import RuntimeAdapter

class NoProvider:
    def capabilities(self):return {"transport":"fixture-only","project_execution":False}
    def model(self,p):return "not-authorized"
    def admission(self,p):return False

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--ready",required=True);p.add_argument("--dagu",required=True);args=p.parse_args()
    root=pathlib.Path(args.root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    ledger=Ledger(root/"runs")
    adapter=RuntimeAdapter(root/"agents",NoProvider())
    api=WorkflowAPI(ledger,lambda principal,project,operation,target:principal=="fixture-owner" and project=="fixture")
    key=secrets.token_hex(24);csrf=secrets.token_hex(24)
    # All inputs here are synthetic. No real provider identity/usage or catalog data.
    projection=project_projection(catalog(),{"gh:1"})
    # A10 fixture's gh:1 is mapped to A8 fixture scope by this test-only bridge.
    resources=dashboard_view({"schema_version":VERSION,"workers":[{"id":"fixture-worker","available":True,"observed_at":time.time(),"cpu_busy_percent":None}],"providers":[]},{"schema_version":"usage.v1","observations":[]})
    fixture_digest=digest(fixture())
    threads=[];closing=threading.Event()
    def dispatch():
        if not closing.wait(3):Dispatcher(Ledger(root/"runs"),args.dagu).run_next()
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
        def translate_path(self,path):
            # Static assets only. No traversal or arbitrary filesystem reads.
            route=urlsplit(path).path
            relative=route.removeprefix("/refine/") if route.startswith("/refine/") else "not-found"
            if relative=="":relative="index.html"
            if relative in {"index.html","manifest.webmanifest","sw.js","icon.svg","icon-192.png","icon-512.png","version.json"} or (relative.startswith("assets/") and len(relative.split("/"))==2 and relative.endswith((".js",".css"))):
                return str(ROOT/"dashboard-refine/dist"/relative)
            return str(root/"not-found")
        def end_headers(self):
            self.send_header("Cache-Control","no-store")
            super().end_headers()
        def response(self,status,body):
            raw=json.dumps(body).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
        def authorized(self):
            return self.headers.get("Cookie","")==("a1_test="+key)
        def do_GET(self):
            u=urlsplit(self.path)
            if not u.path.startswith("/api/"):return super().do_GET()
            if not self.authorized():return self.response(401,{})
            try:
                if u.path=="/api/v2/command-center":
                    with ledger.connection() as db:
                        runs=[dict(x) for x in db.execute("SELECT id AS run_id,project,state FROM runs WHERE principal='fixture-owner' AND project='fixture' ORDER BY created DESC")]
                    return self.response(200,{"schema_version":"2.0","execution_mode":"synthetic","projects":projection,"resources":resources,
                        "agents":[{"id":"fixture-engine","label":"A8 synthetic engine","available":True},{"id":"codex","label":"A2 "+adapter.capabilities()["transport"],"available":False}],
                        "workflows":[{"id":"P01-fixture","definition_digest":fixture_digest,"project_ids":["gh:1"],"agent_ids":["fixture-engine"],"enabled":True}],
                        "runs":runs,"approvals":[],"capabilities":{"submit":True,"cancel":True,"approve":False},"csrf_token":csrf})
                parts=u.path.split("/")
                if parts[:4]==["","api","v2","workflow-runs"] and len(parts) in (5,6):
                    run=parts[4]
                    if len(parts)==5:return self.response(200,api.status("fixture-owner","fixture",run))
                    query=parse_qs(u.query);after=int(query.get("after",["0"])[0]);limit=int(query.get("limit",["50"])[0])
                    if parts[5] in ("events","artifacts"):return self.response(200,getattr(api,parts[5])("fixture-owner","fixture",run,after,limit))
                return self.response(404,{})
            except PermissionError:return self.response(403,{})
            except (ValueError,KeyError):return self.response(400,{})
        def do_POST(self):
            if not self.authorized() or self.headers.get("X-Dvir-CSRF")!=csrf or self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}":return self.response(403,{})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=16000:return self.response(400,{})
                body=json.loads(self.rfile.read(length))
                if self.path=="/api/v2/workflow-runs":
                    if set(body)!={"project_id","agent_id","workflow_id","definition_digest","idempotency_key","inputs"} or body.pop("project_id")!="gh:1" or body.pop("agent_id")!="fixture-engine":return self.response(403,{})
                    result=api.submit("fixture-owner","fixture",body)
                    # Actual A8 engine; no model invocation. Multiple dispatch calls
                    # cannot run the same job twice because A8 owns locking/fencing.
                    t=threading.Thread(target=dispatch,daemon=True);threads.append(t);t.start()
                    return self.response(200,result)
                parts=self.path.split("/")
                if len(parts)==6 and parts[:4]==["","api","v2","workflow-runs"] and parts[5]=="cancel" and body=={}:
                    return self.response(200,api.cancel("fixture-owner","fixture",parts[4]))
                return self.response(403,{})
            except PermissionError:return self.response(403,{})
            except (ValueError,KeyError):return self.response(409,{})
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    ready=pathlib.Path(args.ready)
    fd=os.open(ready,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:json.dump({"origin":f"http://127.0.0.1:{server.server_port}","cookie":key},f)
    try:server.serve_forever()
    finally:
        closing.set();server.server_close()
        for t in threads:t.join(timeout=30)
if __name__=="__main__":main()
