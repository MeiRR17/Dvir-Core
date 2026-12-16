"""Private Dvir-Core dashboard with allowlisted local service actions."""
import argparse
import socket
import socketserver
import hardware
import model_lifecycle
import knowledge_actions
import workflow_actions
import api_contract
import gateway_status
import plan_overview
import project_inventory
import resource_history
import resource_incidents
import service_actions
import service_diagnostics
import threading
import cleanup_review
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
ROOT=Path.home()/"Library/Application Support/Dvir-Core/maintenance"
PORT=8766
HOSTS={f"127.0.0.1:{PORT}",f"localhost:{PORT}"}
CACHE=(0,None)
CACHE_LOCK=threading.Lock()

def cmd(*args):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=4)
        return p.stdout.strip() if p.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired): return None

def local_json(path):
    try:
        with path.open() as f:return json.load(f)
    except (OSError,ValueError): return None

def snapshot():
    d=shutil.disk_usage("/System/Volumes/Data")
    swap=cmd("/usr/sbin/sysctl","-n","vm.swapusage")
    memory=cmd("/usr/sbin/sysctl","-n","hw.memsize")
    launch=cmd("/bin/launchctl","print","gui/"+str(os.getuid())+"/com.dvircore.external-workspace")
    def field(pattern):
        m=re.search(pattern,launch or "");return int(m.group(1)) if m else None
    ws=local_json(ROOT/"external-workspace.json") or {}
    reports=sorted(ROOT.glob("storage-*.json"),key=lambda x:x.stat().st_mtime,reverse=True)
    scan=None; latest={}; dupes=None
    for path in reports[:40]:
        report=local_json(path)
        if not report: continue
        if scan is None: scan=report
        at=report.get("created_at")
        for k,v in report.get("targets",{}).items():
            if k not in latest:
                latest[k]={"name":k,"bytes":v["allocated_bytes"],"logical_bytes":v.get("logical_bytes"),"files":v["files"],"complete":v["complete"],"policy":v["policy"],"at":at}
        dd=report.get("duplicates")
        if dd and dupes is None:
            dupes={**{k:dd[k] for k in ("group_count","logical_duplicate_bytes","partial")},"at":at}
    targets=sorted(latest.values(),key=lambda v:v["bytes"],reverse=True)
    registry=json.loads((HERE/"registry.json").read_text())
    adoption={}
    for filename in ("tool-adoption.json","batch2-adoption.json","mcp-adoption.json","batch3-adoption.json","batch4-adoption.json","batch5-adoption.json","peekaboo-adoption.json"):
        record=local_json(ROOT/filename) or {}
        for rank,evidence in (record.get("tools") or {}).items():
            adoption[rank]=(evidence,record.get("at"))
    for item in registry:
        paths=item.get("paths",[])
        item["detected"]=any(Path(p).expanduser().exists() for p in paths) if paths else None
        item["evidence"],item["evidence_at"]=adoption.get(str(item["rank"]),(None,None))
    service_root=ROOT.parent/"services"
    local_services=[]
    engine=cmd("/opt/homebrew/bin/docker","--context","colima-dvir-core","info","--format","{{.ServerVersion}}")
    running=cmd("/opt/homebrew/bin/docker","--context","colima-dvir-core","ps","--format",'{{.Label "com.docker.compose.project"}} {{.Label "com.docker.compose.service"}}') if engine else None
    for key,title in (("uptime-kuma","Uptime Kuma"),("activepieces","Activepieces"),("paperless","Paperless-ngx"),("searxng","SearXNG"),("open-webui","Open WebUI")):
        prepared=(service_root/key/"compose.json").is_file()
        status="running" if running and "dvir-"+key+" app" in running.splitlines() else ("dependent-running" if running and any(line.startswith("dvir-"+key+" ") for line in running.splitlines()) else "engine unavailable" if prepared and not engine else "unknown" if prepared and running is None else "prepared" if prepared else "not prepared")
        verification=local_json(service_root/key/"verification.json") or {}
        verified_at=verification.get("at") if verification.get("status")=="http-verified" else None
        local_services.append({"key":key,"name":title,"status":status,"verified_at":verified_at,"port":service_actions.KEYS[key]})
        if verified_at:
            rank={"activepieces":6,"paperless":35,"searxng":37,"open-webui":39,"uptime-kuma":50}[key]
            for item in registry:
                if item["rank"]==rank:
                    item["evidence"]={"status":"http-verified","version":None,"detail":"Previously passed HTTP readiness and loopback checks; current container state: "+status}
                    item["evidence_at"]=verified_at
                    item["detected"]=True
    pending_reasons={15:"Chrome Web Store installation and permission consent required",16:"Release checksum matched; macOS code signature verification failed",27:"Release checksum matched; macOS code signature verification failed"}
    for item in registry:
        if item["rank"] in pending_reasons and item["evidence"] is None:item["pending_reason"]=pending_reasons[item["rank"]]
    knowledge=local_json(ROOT.parent/"knowledge/status.json")
    workflow=local_json(ROOT/"workflow-health.json")
    gateway=gateway_status.snapshot()
    if gateway is not None:gateway["native_probe"]=local_json(ROOT/"gateway-probe.json")
    agent_deck=None
    agent_raw=cmd("/opt/homebrew/bin/agent-deck","status","--json")
    if agent_raw:
        try:
            a=json.loads(agent_raw)
            agent_deck={k:a[k] for k in ("waiting","running","idle","error","stopped","total") if type(a.get(k)) is int and a[k]>=0}
        except (ValueError,TypeError): pass
    count=field(r"runs = (\d+)"); exitcode=field(r"last exit code = (-?\d+)")
    modules=[
        {"name":"External Workspace Manager","status":"healthy" if count and exitcode==0 else "unknown","detail":"LaunchAgent; last exit code "+str(exitcode)},
        {"name":"Storage Manager","status":"available" if scan else "unknown","detail":"On-demand read-only scan"},
        {"name":"macOS Maintenance","status":"available","detail":"Scoped package and configuration commands"},
        {"name":"Desktop Controller","status":"available","detail":"Targeted GUI operations; no live permission check"},
        {"name":"Screen Capture","status":"available","detail":"Local capture tested; vision interpretation pending"},
        {"name":"Agent Gateway","status":"partial" if gateway is not None else "unverified","detail":"Local task metadata only; authentication and current quota not inferred"},
        {"name":"Agent Deck","status":"available" if agent_deck is not None else "unknown","detail":"Managed sessions only; other agent sessions not counted"},
        {"name":"Resource Manager","status":"partial","detail":"Live display, memory, swap and CPU load; periodic local resource samples"},
        {"name":"Browser Intelligence","status":"partial","detail":"Chrome workspace control only"},
        {"name":"Knowledge Engine","status":"available" if knowledge is not None else "planned","detail":"Explicit-file conversion and local lexical retrieval; no personal corpus auto-indexed"},
        {"name":"Workflow Engine","status":"available" if workflow and workflow.get("status")=="succeeded" else "partial","detail":"Dagu on-demand maintenance workflow; no scheduler"},
        {"name":"Device Continuity","status":"planned","detail":"No cross-device status feed"}
    ]
    hw=hardware.snapshot()
    try:history=resource_history.read(ROOT/"resource-history.json")
    except OSError:history=[]
    projects=project_inventory.snapshot()
    process_metrics=local_json(ROOT/"process-metrics.json")
    incidents=resource_incidents.derive(history)
    return api_contract.envelope({"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"disk":{"total":d.total,"free":d.free,"used":d.total-d.free},
        "local_services":local_services,"service_diagnostics":service_diagnostics.snapshot(),"container_engine":engine,"knowledge":knowledge,"semantic_benchmark":local_json(ROOT/"semantic-benchmark.json"),"pdf_benchmark":local_json(ROOT/"pdf-benchmark.json"),"transcription_benchmark":local_json(ROOT/"transcription-benchmark.json"),"research_import_evidence":local_json(ROOT/"research-import-evidence.json"),"workflow":workflow,"workflow_operations":workflow_actions.snapshot(),"workflow_retry_evidence":local_json(ROOT/"workflow-retry-evidence.json"),"gateway":gateway,"plan_overview":plan_overview.snapshot(),"assignment_preview":local_json(ROOT/"assignment-preview.json"),"agent_deck":agent_deck,"hardware":hw,"model_runtime":model_lifecycle.snapshot(),"model_lifecycle_evidence":local_json(ROOT/"model-lifecycle.json"),"projects":projects,"resource_history":history,"process_metrics":process_metrics,"resource_incidents":incidents,"scoped_mcp":local_json(ROOT/"scoped-mcp.json"),"browser_acceptance":local_json(ROOT/"browser-acceptance.json"),"code_acceptance":local_json(ROOT/"code-acceptance.json"),"roadmap":local_json(HERE/"roadmap.json"),"memory_bytes":int(memory) if memory and memory.isdigit() else None,"swap":swap,
        "workspace":{"registered":launch is not None,"runs":count,"last_exit":exitcode,"interval":field(r"run interval = (\d+)"),
                     "windows":len(ws.get("ids",[])) if ws else None,"connected":ws.get("connected"),"page":ws.get("page")},
        "cleanup_review":cleanup_review.build_queue(targets,dupes),"storage_protection":cleanup_review.protection(targets),"backup_rehearsal":local_json(ROOT/"backup-rehearsal.json"),"storage":{"at":scan.get("created_at") if scan else None,"targets":targets,"duplicates":dupes},"modules":modules,"registry":registry})

def cached():
    global CACHE
    with CACHE_LOCK:
        if time.monotonic()-CACHE[0]>15 or CACHE[1] is None:CACHE=(time.monotonic(),snapshot())
        return CACHE[1]

class Handler(BaseHTTPRequestHandler):
    def _shared_api(self):
        shared=getattr(self.server,"shared_routes",None)
        if shared is None:return False
        # Only exact known static asset paths reach the legacy GET dispatcher.
        # All other paths (including malformed or encoded API aliases) enter
        # the strict shared router; legacy API actions cannot fall through.
        # The HTTP parser normalizes leading // before do_GET. Check the raw
        # target and transport before entering the static allowlist.
        parts=self.requestline.split()
        static_transport=(len(parts)==3 and parts[1]==self.path
            and len(self.headers.get_all("Host",[]))==1
            and self.headers.get("Host") in self.server.allowed_hosts
            and not any(self.headers.get_all(k,[]) for k in ("Transfer-Encoding","Forwarded",
                "X-Forwarded-For","X-Forwarded-Host","X-Forwarded-Proto","Authorization"))
            and self.headers.get_all("Content-Length",[]) in ([],["0"])
            and len(self.headers.get_all("Origin",[]))<=1
            and len(self.headers.get_all("Sec-Fetch-Site",[]))<=1
            and self.headers.get("Origin") in (None,"http://"+self.headers.get("Host","")))
        if static_transport and self.command=="GET" and (self.path in ("/","/refine/","/legacy/","/app.js","/tabler.min.css",
            "/refine/manifest.webmanifest","/refine/sw.js","/refine/icon.svg","/refine/icon-192.png",
            "/refine/icon-512.png","/refine/version.json") or
            re.fullmatch(r"/refine/assets/[A-Za-z0-9_.-]+\.(js|css)",self.path)):
            return False
        shared.handle(self)
        return True
    def do_GET(self):
        if self._shared_api():return
        route=urlsplit(self.path).path
        # Permit ordinary top-level navigation from an external link, not
        # cross-origin API requests, frames, or subresources.
        navigation=(route in ("/","/refine/","/legacy/") and self.headers.get("Sec-Fetch-Mode")=="navigate"
                    and self.headers.get("Sec-Fetch-Dest")=="document")
        if self.headers.get("Host") not in getattr(self.server,"allowed_hosts",HOSTS) or (self.headers.get("Sec-Fetch-Site")=="cross-site" and not navigation):
            self.send_error(403);return
        if route=="/" and (HERE/"refine/index.html").is_file():
            self.send_response(302);self.send_header("Location","/refine/");self.send_header("Cache-Control","no-store");self.end_headers();return
        try:
            if route=="/api/status": data=json.dumps(cached()).encode();mime="application/json"
            elif route=="/api/control-token" and self.headers.get("Sec-Fetch-Site")=="same-origin":data=json.dumps({"token":service_actions.TOKEN}).encode();mime="application/json"
            elif route=="/refine/":
                data=(HERE/"refine/index.html").read_bytes();mime="text/html; charset=utf-8"
            elif route in ("/refine/manifest.webmanifest","/refine/sw.js","/refine/icon.svg","/refine/icon-192.png","/refine/icon-512.png","/refine/version.json"):
                name=route.rsplit("/",1)[-1]
                mime={"manifest.webmanifest":"application/manifest+json","sw.js":"text/javascript","icon.svg":"image/svg+xml","icon-192.png":"image/png","icon-512.png":"image/png","version.json":"application/json"}[name]
                data=(HERE/"refine"/name).read_bytes()
            elif re.fullmatch(r"/refine/assets/[A-Za-z0-9_.-]+\.(js|css)",route):
                path=HERE/"refine/assets"/route.rsplit("/",1)[-1]
                data=path.read_bytes();mime="text/javascript" if path.suffix==".js" else "text/css"
            elif route in ("/","/legacy/","/app.js","/tabler.min.css"):
                name={"/":"index.html","/legacy/":"index.html","/app.js":"app.js","/tabler.min.css":"tabler.min.css"}[route]
                data=(HERE/name).read_bytes();mime={"/":"text/html; charset=utf-8","/legacy/":"text/html; charset=utf-8","/app.js":"text/javascript","/tabler.min.css":"text/css"}[route]
            else:self.send_error(404);return
        except Exception:
            self.send_error(503,"Local data unavailable");return
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers();self.wfile.write(data)
    def do_POST(self):
        if self._shared_api():return
        global CACHE
        if self.path not in ("/api/service-action","/api/project-refresh","/api/knowledge-action","/api/workflow-action"):self.send_error(404);return
        if not service_actions.permitted(self.headers,HOSTS):self.send_error(403);return
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=(knowledge_actions.MAX_BODY if self.path=="/api/knowledge-action" else 512):raise ValueError()
            self.connection.settimeout(5)
            raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError()
            self.connection.settimeout(None)
            if self.path=="/api/service-action":action,key=service_actions.parse(raw)
            elif self.path=="/api/knowledge-action":knowledge_args=knowledge_actions.parse(raw)
            elif self.path=="/api/workflow-action":workflow_actions.parse(raw)
            elif service_actions.strict_json(raw)!={"action":"refresh"}:raise ValueError()
        except (ValueError,TypeError,RecursionError,socket.timeout):
            self.send_error(400);return
        if self.path=="/api/project-refresh":
            status,result=project_inventory.refresh(HERE/"roadmap.json")
        elif self.path=="/api/knowledge-action":
            status,result=knowledge_actions.execute(knowledge_args)
        elif self.path=="/api/workflow-action":
            status,result=workflow_actions.execute()
        else:
            status,result=service_actions.execute(action,key,ROOT.parent/"services",HERE/"service-controller"/"control.py")
        with CACHE_LOCK:CACHE=(0,None)
        data=json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers();self.wfile.write(data)
    def do_HEAD(self):
        if not self._shared_api():self.send_error(405)
    do_PUT=do_HEAD
    do_DELETE=do_HEAD
    do_PATCH=do_HEAD
    do_OPTIONS=do_HEAD
    def log_message(self,*args):pass

class SharedLoopbackHTTPServer(ThreadingHTTPServer):
    """Numeric IPv4 loopback needs no synchronous reverse DNS on startup."""
    def server_bind(self):
        if self.server_address[0]!="127.0.0.1":
            raise ValueError("shared server requires numeric loopback")
        # HTTPServer.server_bind normally calls socket.getfqdn, which may
        # block in the Darwin system resolver. Keep TCPServer's standard
        # binding/options and use the actual numeric bound address instead.
        socketserver.TCPServer.server_bind(self)
        self.server_name,self.server_port=self.server_address[:2]

def create_server(port=PORT,shared_root=None,portfolio=None,project_id=None):
    if type(port) is not int or not 0<=port<=65535:raise ValueError("invalid port")
    shared=None
    if any(x is not None for x in (shared_root,portfolio,project_id)):
        if not all(x is not None for x in (shared_root,portfolio,project_id)):
            raise ValueError("complete shared configuration required")
        from shared_routes import SharedRoutes
        shared=SharedRoutes(shared_root,portfolio,project_id)
    elif port!=PORT:
        raise ValueError("alternate port only for explicit shared mode")
    server_class=SharedLoopbackHTTPServer if shared is not None else ThreadingHTTPServer
    http=server_class(("127.0.0.1",port),Handler)
    http.shared_routes=shared
    http.allowed_hosts={f"127.0.0.1:{http.server_port}",f"localhost:{http.server_port}"}
    return http

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--snapshot",action="store_true")
    p.add_argument("--shared-root")
    p.add_argument("--portfolio")
    p.add_argument("--project-id")
    p.add_argument("--port",type=int,default=PORT)
    a=p.parse_args()
    if a.snapshot:
        if any(x is not None for x in (a.shared_root,a.portfolio,a.project_id)):p.error("snapshot is legacy-only")
        print(json.dumps(snapshot(),indent=2))
    else:
        with create_server(a.port,a.shared_root,a.portfolio,a.project_id) as http:
            http.serve_forever()

