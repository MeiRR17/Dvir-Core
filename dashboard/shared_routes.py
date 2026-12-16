"""Product dashboard v2 routes; explicitly commissioned local synthetic slice.

The local owner provisions exact grants out-of-band in the A8 ledger. A cookie
is a bearer session secret; no request can mint it, choose a principal or grant
itself a workflow. The same grant is used by the local MCP stdio entrypoint.
Never expose remotely: this is not a remote identity provider.
"""
import hashlib
import hmac
import json
import re
import socket
import sqlite3
import os
import stat
import time
import contextlib
import sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
sys.path.insert(0,str(REPO/"integrations/mcp"))
from pilot_backend import PilotBackend, PRINCIPAL, PROJECT, TOKEN, session_hash
from runtime_bridge import RuntimeBridge
from workflows.contract import digest
from workflows.library import fixture
from integrations.portfolio.api import PortfolioAPI, CatalogUnavailable
from dashboard.resource_admission import SharedAdmission
from dashboard.resource_intelligence import VERSION
from dashboard.service_actions import strict_json

BASE="/api/v2"
COOKIE="dvir_session"
RUN=re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z")
PROJECT_ID=re.compile(r"gh:[0-9]{1,20}\Z")
BODY_FIELDS={"project_id","agent_id","workflow_id","definition_digest","idempotency_key","inputs"}
MAX_BODY=16000

class HTTPError(Exception):
    def __init__(self,status,code):
        self.status,self.code=status,code

def one(headers,name,required=False):
    v=headers.get_all(name,[])
    if len(v)>1 or (required and len(v)!=1):
        raise HTTPError(400,"ambiguous_headers")
    return v[0] if v else None

def cookie_token(headers):
    raw=one(headers,"Cookie")
    if raw is None or len(raw)>4096:
        raise HTTPError(401,"authentication_required")
    matches=[]
    for part in raw.split(";"):
        name,sep,value=part.strip().partition("=")
        if sep and name==COOKIE: matches.append(value)
    if len(matches)!=1 or TOKEN.fullmatch(matches[0]) is None:
        raise HTTPError(401,"authentication_required")
    return matches[0]

def csrf_for(token,host):
    return hmac.new(bytes.fromhex(token),("dvir-v2-csrf:"+host).encode(),hashlib.sha256).hexdigest()

def parse_target(target):
    if (not isinstance(target,str) or len(target)>2048 or not target.startswith("/")
        or target.startswith("//") or "\\" in target or any(ord(c)<32 or ord(c)>126 for c in target)):
        raise HTTPError(400,"invalid_target")
    try:
        u=urlsplit(target)
    except ValueError:
        raise HTTPError(400,"invalid_target")
    if u.scheme or u.netloc or u.fragment or "//" in u.path:
        raise HTTPError(400,"invalid_target")
    # Only A10's canonical encoded colon is accepted; never decode route separators.
    path=u.path.replace("%3A",":").replace("%3a",":")
    if "%" in path or any(p in (".","..") for p in path.split("/")):
        raise HTTPError(400,"invalid_target")
    try:
        query=parse_qs(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=4)
    except ValueError:
        raise HTTPError(400,"invalid_query")
    if any(len(v)!=1 for v in query.values()):
        raise HTTPError(400,"invalid_query")
    return path,{k:v[0] for k,v in query.items()}

def bounded_int(raw,lo,hi):
    if not re.fullmatch(r"[0-9]{1,16}",raw):
        raise HTTPError(400,"invalid_cursor")
    n=int(raw)
    if not lo<=n<=hi: raise HTTPError(400,"invalid_cursor")
    return n

def respond(handler,status,data):
    raw=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode()
    handler.close_connection=True
    handler.send_response(status)
    for k,v in (("Content-Type","application/json"),("Content-Length",str(len(raw))),
                ("Cache-Control","no-store, private"),("Pragma","no-cache"),
                ("Vary","Cookie, Authorization"),("X-Content-Type-Options","nosniff"),
                ("Referrer-Policy","no-referrer"),("Connection","close"),
                ("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")):
        handler.send_header(k,v)
    handler.end_headers()
    if handler.command!="HEAD":handler.wfile.write(raw)

class SharedRoutes:
    def __init__(self,root,catalog,project_id):
        self.root=Path(root)
        self.catalog=Path(catalog)
        if (not self.root.is_absolute() or not self.root.is_dir() or self.root.is_symlink()
            or not self.catalog.is_absolute() or not PROJECT_ID.fullmatch(project_id)):
            raise ValueError("trusted local paths and scoped project required")
        self.project_id=project_id
        # Only commissioned private state: unauthenticated requests cannot create a ledger.
        self.state=self.root/"state.sqlite3"
        for path,kind in ((self.root,stat.S_ISDIR),(self.state,stat.S_ISREG)):
            s=path.lstat()
            if not kind(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
                raise PermissionError("private commissioned ledger required")

    def _authenticate(self,h,host):
        token=cookie_token(h.headers)
        try:
            if self.state.is_symlink():raise PermissionError("ledger unavailable")
            with contextlib.closing(sqlite3.connect(self.state.as_uri()+"?mode=ro",uri=True,timeout=3)) as db:
                if not db.execute("SELECT 1 FROM mcp_pilot_grants WHERE session_hash=? AND principal=? AND project=? AND revoked=0 AND expires>?",(session_hash(token),PRINCIPAL,PROJECT,time.time())).fetchone():
                    raise PermissionError("session unavailable")
            backend=PilotBackend(self.root,token,integrated=True)
        except PermissionError:
            raise HTTPError(401,"authentication_required") from None
        return backend,csrf_for(token,host)

    def _portfolio(self,backend):
        def allow(p,j,op,target):
            backend.require_session()
            return p==PRINCIPAL and ((op=="portfolio.list" and j is None) or
                (op=="portfolio.read" and j==self.project_id))
        return PortfolioAPI(self.catalog,allow)

    def _resources(self,backend):
        backend.require_session()
        # A6 view of the SAME ledger reservations. No native quota or actual
        # host resource assertion is fabricated from the synthetic worker.
        gate=SharedAdmission(backend.ledger.path,
             lambda:{"schema_version":VERSION,"workers":[],"providers":[],"approvals":[]},
             lambda:{"schema_version":"usage.v1","observations":[]},
             lambda *_:False)
        data=gate.view()
        backend.require_session()
        return data

    def _body(self,h,host,csrf):
        if (one(h.headers,"Origin",True)!="http://"+host or
            one(h.headers,"Sec-Fetch-Site",True)!="same-origin"):
            raise HTTPError(403,"origin_denied")
        v=one(h.headers,"X-Dvir-CSRF")
        if not isinstance(v,str) or not v.isascii() or not hmac.compare_digest(v,csrf):
            raise HTTPError(403,"csrf_denied")
        if one(h.headers,"Content-Type",True)!="application/json":
            raise HTTPError(415,"json_required")
        length=one(h.headers,"Content-Length",True)
        if not re.fullmatch(r"[1-9][0-9]{0,4}",length) or int(length)>MAX_BODY:
            raise HTTPError(400,"invalid_length")
        h.connection.settimeout(5)
        raw=h.rfile.read(int(length))
        if len(raw)!=int(length):raise HTTPError(400,"incomplete_body")
        return strict_json(raw)

    def _route(self,h,host,path,q,backend,csrf):
        bridge=RuntimeBridge(backend,backend.authorize)
        portfolio=self._portfolio(backend)
        d=fixture()
        if h.command=="GET":
            if path==BASE+"/command-center" and not q:
                projects=portfolio.list(PRINCIPAL)
                owned=backend.list_owned()
                eligible=self.project_id in {p["project_id"] for p in projects["projects"]}
                approvals=[{**x,"project_id":self.project_id,"agent_id":"fixture-engine"} for x in owned["approved_submissions"]] if eligible else []
                result={"schema_version":"2.0","execution_mode":"synthetic","projects":projects,
                    "resources":self._resources(backend),
                    "agents":[{"id":"fixture-engine","label":"A8 integrated synthetic engine","available":eligible},
                              {"id":"codex","label":"A2 native provider — not admitted","available":False}],
                    "workflows":[{"id":d["id"],"definition_digest":digest(d),"project_ids":[self.project_id] if eligible else [],
                                  "agent_ids":["fixture-engine"],"enabled":eligible}],
                    "runs":owned["runs"],"approvals":[],"approved_submissions":approvals,
                    "capabilities":{"submit":eligible and bool(approvals),"cancel":True,"approve":False},"csrf_token":csrf}
                backend.require_session()
                return 200,result
            if path==BASE+"/portfolio" and not q:
                return 200,portfolio.list(PRINCIPAL)
            if path.startswith(BASE+"/portfolio/") and not q:
                return 200,portfolio.select(PRINCIPAL,path.removeprefix(BASE+"/portfolio/"))
            if path==BASE+"/resources" and not q:
                return 200,self._resources(backend)
            if path==BASE+"/workflow-runs" and not q:
                return 200,{"runs":backend.list_owned()["runs"]}
            if path==BASE+"/workflow-runs/by-key" and set(q)=={"idempotency_key"}:
                try: result=backend.lookup(q["idempotency_key"])
                except PermissionError: result=None
                if result is None:raise HTTPError(404,"submission_unknown")
                return 200,result
            prefix=BASE+"/workflow-runs/"
            if path.startswith(prefix):
                parts=path.removeprefix(prefix).split("/")
                run=parts[0]
                if not RUN.fullmatch(run):raise HTTPError(404,"not_found")
                if len(parts)==1 and not q:
                    return 200,bridge.status(PRINCIPAL,PROJECT,run)
                if len(parts)==2 and parts[1] in ("events","artifacts") and set(q)<={"after","limit"}:
                    after=bounded_int(q.get("after","0"),0,2**53-1)
                    limit=bounded_int(q.get("limit","50"),1,50)
                    return 200,getattr(bridge,parts[1])(PRINCIPAL,PROJECT,run,after,limit)
            raise HTTPError(404,"not_found")
        if h.command!="POST":raise HTTPError(405,"method_denied")
        if q:raise HTTPError(400,"invalid_query")
        body=self._body(h,host,csrf)
        if path==BASE+"/workflow-runs":
            if type(body) is not dict or set(body)!=BODY_FIELDS:raise HTTPError(400,"invalid_request")
            if body["project_id"]!=self.project_id or body["agent_id"]!="fixture-engine":
                raise HTTPError(403,"scope_denied")
            # A10's catalog is read-only, not execution authority. Only the
            # fixed fixture mapping + separately provisioned exact grant can run.
            portfolio.select(PRINCIPAL,self.project_id)
            req={k:body[k] for k in ("workflow_id","definition_digest","idempotency_key","inputs")}
            req.update(workflow_version=d["version"],input_digest=digest(body["inputs"]))
            return 200,bridge.submit(PRINCIPAL,PROJECT,req)
        m=re.fullmatch(BASE+r"/workflow-runs/([a-f0-9-]{36})/cancel",path)
        if m and RUN.fullmatch(m[1]):
            if body!={}:raise HTTPError(400,"invalid_request")
            return 200,bridge.cancel(PRINCIPAL,PROJECT,m[1])
        # Approvals and any unrecognized mutation stay disabled.
        raise HTTPError(403,"action_disabled")

    def handle(self,h):
        try:
            host=one(h.headers,"Host",True)
            allowed={f"127.0.0.1:{h.server.server_port}",f"localhost:{h.server.server_port}"}
            if h.client_address[0]!="127.0.0.1" or host not in allowed:
                raise HTTPError(403,"host_denied")
            if any(h.headers.get_all(k,[]) for k in ("Transfer-Encoding","Forwarded","X-Forwarded-For","X-Forwarded-Host","X-Forwarded-Proto","Authorization")):
                raise HTTPError(403,"unsupported_transport")
            origin=one(h.headers,"Origin")
            site=one(h.headers,"Sec-Fetch-Site")
            if (origin is not None and origin!="http://"+host) or site not in (None,"same-origin"):
                raise HTTPError(403,"origin_denied")
            # BaseHTTPRequestHandler normalizes leading double slashes. Reject
            # the original target if the parser changed it.
            parts=h.requestline.split()
            if len(parts)!=3 or parts[1]!=h.path:raise HTTPError(400,"invalid_target")
            path,q=parse_target(h.path)
            if not path.startswith(BASE+"/"):raise HTTPError(403,"legacy_route_disabled")
            if h.command=="GET" and one(h.headers,"Content-Length") not in (None,"0"):
                raise HTTPError(400,"unexpected_body")
            backend,csrf=self._authenticate(h,host)
            code,data=self._route(h,host,path,q,backend,csrf)
            backend.require_session()
            respond(h,code,data)
        except HTTPError as e:respond(h,e.status,{"error":e.code})
        except PermissionError:respond(h,403,{"error":"denied"})
        except CatalogUnavailable:respond(h,503,{"error":"catalog_unavailable"})
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError,socket.timeout):
            respond(h,400,{"error":"invalid_request"})
        except sqlite3.IntegrityError:respond(h,409,{"error":"state_conflict"})
        except (OSError,sqlite3.Error):respond(h,503,{"error":"backend_unavailable"})
