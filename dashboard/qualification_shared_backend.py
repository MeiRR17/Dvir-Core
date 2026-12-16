"""Real product HTTP handler + MCP stdio + A8 integrated Dagu, private disposable data.
No A1 test server, provider calls, remote access, live catalog, or installed service.
"""
import asyncio
import http.client as http_client
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"dashboard"),str(ROOT),str(ROOT/"integrations/mcp")]
from server import create_server, Handler
from pilot_backend import provision_fixture_grant, revoke_fixture_grant, PilotBackend, PRINCIPAL, PROJECT
from workflows.contract import digest
from workflows.library import fixture
from workflows.ledger import Ledger
from workflows.runtime import Dispatcher
from dashboard.resource_final_admission import CanonicalAdmission
from dashboard.qualification_pwa import staged_pwa
import re
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

def approved(key,goal="Synthetic C003 approved task"):
    d=fixture()
    return {"workflow_id":d["id"],"workflow_version":d["version"],"definition_digest":digest(d),
            "input_digest":digest({"goal":goal}),"idempotency_key":key,"inputs":{"goal":goal}}

def catalog_row(i):
    return {"schema_version":1,"project_id":"gh:"+str(i),
            "repository":{"id":str(i),"full_name":"example/fixture-"+str(i),"visibility":"private",
                          "default_branch":"main","archived":False,"size_kib":1},
            "division":"software","tags":[],"status":"unverified","maturity":"unknown","priority":None,
            "workflow_refs":[{"id":"P01","version":None}],"resources":{"additional_spend_limit":0,"max_concurrency":1},
            "data_classification":"private","allowed_tools":[],"allowed_workers":[],
            "policy":{"execution":"deny","external_publication":"approval_required"},"evidence":[]}

def body(req):
    return {**{k:req[k] for k in ("workflow_id","definition_digest","idempotency_key","inputs")},
            "project_id":"gh:1","agent_id":"fixture-engine"}

def mcp_args(req):
    return {**{k:v for k,v in req.items() if k!="inputs"},"goal":req["inputs"]["goal"]}

def make_catalog(root):
    p=root/"catalog.json"
    p.write_text(json.dumps({"schema_version":1,"classification":"private","count":2,
          "projects":[catalog_row(1),catalog_row(2)],
          "edges":[{"from":"gh:1","to":"gh:2","type":"service","verification":"proposed","evidence":"fixture"}]}))
    p.chmod(0o600)
    return p

async def qualify(dagu):
    with staged_pwa(ROOT):
        await _qualify(dagu)

async def _qualify(dagu):
    with tempfile.TemporaryDirectory(prefix="dvir-a4-c003-") as directory:
        root=Path(directory)
        state=root/"runs"
        token=secrets.token_hex(32)
        other=secrets.token_hex(32)
        req=approved("c003-success")
        queued=approved("c003-queued-cancel")
        isolated=approved("other-session")
        for t,r in [(token,req),(token,queued),(other,isolated)]:
            provision_fixture_grant(state,t,r,time.time()+600,integrated=True)
        catalog=make_catalog(root)
        http=create_server(0,state,catalog,"gh:1")
        assert http.RequestHandlerClass is Handler
        try:
            PilotBackend(state,token,integrated=False)
        except PermissionError:pass
        else:raise AssertionError("standalone guarded mode accepted")
        assert http.server_address[0]=="127.0.0.1"
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        host=f"127.0.0.1:{http.server_port}"
        origin="http://"+host
        csrf=None
        negatives=0
        def request(method,path,payload=None,*,credential=token,headers=None,expected=200,raw=None):
            nonlocal negatives
            h={"Host":host,"Sec-Fetch-Site":"same-origin"}
            if credential is not None:h["Cookie"]="dvir_session="+credential
            if method=="POST":
                h.update({"Origin":origin,"Content-Type":"application/json","X-Dvir-CSRF":csrf or ""})
            if headers:h.update(headers)
            c=http_client.HTTPConnection("127.0.0.1",http.server_port,timeout=20)
            try:
                c.request(method,path,body=raw if raw is not None else json.dumps(payload) if payload is not None else None,headers=h)
                response=c.getresponse()
                content=response.read()
                assert response.status==expected,(method,path,response.status,expected,content[:300])
                assert "no-store" in response.getheader("Cache-Control",""),(method,path)
                assert "application/json" in response.getheader("Content-Type","")
                if expected>=400:negatives+=1
                return json.loads(content) if content else None
            finally:c.close()
        base="/api/v2/workflow-runs"
        def static_get(path,expected=200,*,extra_headers=(),raw_target=None):
            nonlocal negatives
            c=http_client.HTTPConnection("127.0.0.1",http.server_port,timeout=20)
            try:
                c.putrequest("GET",raw_target or path,skip_host=True)
                c.putheader("Host",host)
                for k,v in extra_headers:c.putheader(k,v)
                c.endheaders()
                response=c.getresponse();data=response.read()
                assert response.status==expected,(path,response.status,expected)
                assert "no-store" in response.getheader("Cache-Control",""),path
                if expected>=400:negatives+=1
                return data,response.getheader("Content-Type","")
            finally:c.close()
        try:
            built=ROOT/"dashboard/refine"
            html,mime=static_get("/refine/")
            assert "text/html" in mime and html==(built/"index.html").read_bytes()
            refs=re.findall(r"""["'](/refine/assets/[A-Za-z0-9_.-]+\.(?:js|css))["']""",html.decode())
            assert any(x.endswith(".js") for x in refs) and any(x.endswith(".css") for x in refs)
            assets=set(refs)|{"/refine/"+str(p.relative_to(built)) for p in (built/"assets").iterdir() if p.suffix in (".js",".css")}
            assets.update("/refine/"+x for x in ("manifest.webmanifest","sw.js","icon.svg","icon-192.png","icon-512.png","version.json"))
            for path in sorted(assets):
                data,mime=static_get(path)
                assert data==(built/path.removeprefix("/refine/")).read_bytes(),path
                if path.endswith(".js"):assert "javascript" in mime,path
                if path.endswith(".css"):assert "text/css" in mime,path
                if path.endswith(".png"):assert "image/png" in mime,path
            manifest=json.loads(static_get("/refine/manifest.webmanifest")[0])
            assert manifest["scope"]=="/refine/" and manifest["start_url"].startswith("/refine/")
            asset=refs[0]
            static_get(asset,400,raw_target="/"+asset)
            static_get(asset,400,extra_headers=(("Host",host),))
            static_get(asset,403,extra_headers=(("X-Forwarded-Host",host),))
            static_get(asset,403,extra_headers=(("Origin","http://evil.invalid"),))
            static_get(asset,403,extra_headers=(("Content-Length","1"),))
            static_get(asset+"?x=1",403)
            static_get("/refine/assets/../server.py",400)
            static_get("/refine/assets/%2e%2e/server.py",400)
            static_get("/refine/assets/secret.json",403)
            static_get("/refine/assets/sub/nested.js",403)
            static_get("/refine/assets/a.js.map",403)
            print(json.dumps({"pwa_static_assets":len(assets)+1,"built_asset_bytes_verified":True,
                              "static_negative_cases":11}),flush=True)
            request("GET","/api/v2/command-center",credential=None,expected=401)
            request("GET","/api/v2/command-center",credential=secrets.token_hex(32),expected=401)
            request("GET","/api/v2/resources",credential=None,expected=401)
            request("GET","/api/v2/portfolio",credential=None,expected=401)
            request("GET","/api/v2/command-center",headers={"Host":"evil.invalid"},expected=403)
            request("GET","/api/v2/command-center",headers={"Origin":"http://evil.invalid"},expected=403)
            request("GET","/api/v2/command-center",headers={"X-Forwarded-Host":host},expected=403)
            request("GET","/api/v2/command-center",headers={"Cookie":"dvir_session="+token+"; dvir_session="+token},expected=401)
            boot=request("GET","/api/v2/command-center")
            csrf=boot["csrf_token"]
            other_csrf=request("GET","/api/v2/command-center",credential=other)["csrf_token"]
            assert other_csrf!=csrf
            request("POST",base,body(req),headers={"X-Dvir-CSRF":other_csrf},expected=403)
            assert boot["schema_version"]=="2.0" and boot["execution_mode"]=="synthetic"
            assert boot["capabilities"]=={"submit":True,"cancel":True,"approve":False}
            assert boot["approvals"]==[] and len(boot["approved_submissions"])==2
            assert {x["project_id"] for x in boot["projects"]["projects"]}=={"gh:1"} and boot["projects"]["edges"]==[]
            assert boot["resources"]["providers"]==[] and boot["resources"]["reserved_jobs"]==0
            assert request("GET","/api/v2/portfolio/gh%3A1")["execution_authorized"] is False
            request("GET","/api/v2/portfolio/gh%3A2",expected=403)
            request("GET",base+"/by-key?idempotency_key=c003-success",expected=404)
            request("POST",base,body(req),headers={"X-Dvir-CSRF":"wrong"},expected=403)
            request("POST",base,body(req),headers={"Origin":"http://evil.invalid"},expected=403)
            request("POST",base,{**body(req),"project_id":"gh:2"},expected=403)
            request("POST",base,{**body(req),"agent_id":"codex"},expected=403)
            request("POST",base,{**body(req),"principal":"fixture-owner"},expected=400)
            request("POST",base,{**body(req),"definition_digest":"0"*64},expected=403)
            request("POST",base,{**body(req),"inputs":{"goal":"changed goal"}},expected=403)
            request("POST",base,{**body(req),"idempotency_key":"unapproved"},expected=403)
            request("POST",base,raw='{"project_id":"gh:1","project_id":"gh:2"}',expected=400)
            request("POST","/api/workflow-action",{},expected=403)
            request("GET","/api/control-token",expected=403)
            request("GET","/api/status",expected=403)
            request("GET","/api%2Fv2/command-center",expected=400)
            request("GET","/api/v2/../status",expected=400)
            request("GET",base+"/by-key?idempotency_key=c003-success&idempotency_key=other-session",expected=400)
            run=request("POST",base,body(req))["run_id"]
            assert request("POST",base,body(req))["run_id"]==run
            assert request("GET",base+"/by-key?idempotency_key=c003-success")["run_id"]==run
            request("GET",base+"/"+run,credential=other,expected=403)
            request("GET",base+"/by-key?idempotency_key=c003-success",credential=other,expected=404)
            request("GET",base+"/"+run+"/events?after=0&limit=51",expected=400)
            request("POST",base+"/"+run+"/approvals/fake",{"decision":"approve","action_digest":"0"*64},expected=403)
            assert request("GET",base+"/"+run)["execution_mode"]=="integrated-fixture"
            env={k:os.environ[k] for k in ("HOME","PATH","TMPDIR","LANG") if k in os.environ}
            env.update(DVIR_PILOT_SESSION_TOKEN=token,PYTHONDONTWRITEBYTECODE="1")
            params=StdioServerParameters(command=sys.executable,args=[str(ROOT/"integrations/mcp/scoped_server.py"),"--shared-root",str(state)],env=env)
            async with stdio_client(params) as (r,w):
                async with ClientSession(r,w) as session:
                    init=await asyncio.wait_for(session.initialize(),15)
                    assert {x.name for x in (await session.list_tools()).tools}=={"runtime_submit","runtime_status","runtime_events","runtime_artifacts","runtime_cancel"}
                    async def mcp(name,args):
                        x=await asyncio.wait_for(session.call_tool(name,args),20)
                        assert not x.isError,name
                        return x.structuredContent or json.loads(next(c.text for c in x.content if c.type=="text"))
                    assert (await mcp("runtime_submit",mcp_args(req)))["run_id"]==run
                    assert (await mcp("runtime_status",{"run_id":run}))["state"]=="queued"
                    # Exactly the existing A8 dispatcher, launched by trusted test controller.
                    result=await asyncio.wait_for(asyncio.to_thread(Dispatcher(Ledger(state),dagu).run_next),100)
                    assert result==run
                    s=request("GET",base+"/"+run)
                    assert s["state"]=="succeeded",s
                    m=await mcp("runtime_status",{"run_id":run})
                    assert m==s
                    assert s["integration"]["phase"]=="completed" and s["integration"]["resource_contract"]=="a6-canonical-v1",s["integration"]
                    assert s["integration"]["release_state"]=="released"
                    with Ledger(state).connection() as db:
                        assert db.execute("SELECT COUNT(*) FROM leases WHERE state='reserved'").fetchone()[0]==0
                    assert s["integration"]["provider_state"]=="completed" and s["integration"]["session_id"]
                    e=request("GET",base+"/"+run+"/events?after=0&limit=2")
                    assert e==await mcp("runtime_events",{"run_id":run,"after":0,"limit":2})
                    nxt=request("GET",base+"/"+run+"/events?after="+str(e["next_cursor"])+"&limit=2")
                    assert [x["seq"] for x in e["items"]+nxt["items"]]==[1,2,3,4]
                    art=request("GET",base+"/"+run+"/artifacts?after=0&limit=50")
                    assert art==await mcp("runtime_artifacts",{"run_id":run,"after":0,"limit":50})
                    nodes={n["id"]:n for n in s["nodes"]}
                    assert len(art["items"])==6 and all(x["sha256"]==digest(nodes[x["node_id"]]["output"]) for x in art["items"])
                    assert request("GET","/api/v2/resources")["reserved_jobs"]==0
                    second=(await mcp("runtime_submit",mcp_args(queued)))["run_id"]
                    assert request("POST",base+"/"+second+"/cancel",{})["state"]=="canceled"
                    assert (await mcp("runtime_status",{"run_id":second}))["state"]=="canceled"
                    assert request("GET",base+"/by-key?idempotency_key=c003-queued-cancel")["run_id"]==second
                    revoke_fixture_grant(state,req["idempotency_key"])
                    request("GET",base+"/"+run,expected=403)
                    request("GET",base+"/by-key?idempotency_key=c003-success",expected=404)
                    assert (await session.call_tool("runtime_status",{"run_id":run})).isError
                    with Ledger(state).connection() as db:
                        assert db.execute("SELECT count(*) FROM runs").fetchone()[0]==2
                        assert db.execute("SELECT count(*) FROM synthetic_tasks").fetchone()[0]==1
                        assert db.execute("SELECT count(*) FROM leases WHERE state='reserved'").fetchone()[0]==0
                    print(json.dumps({"product_handler":True,"loopback_only":True,"http_mcp_same_run":True,
                        "protocol":init.protocolVersion,"canonical_run_id":run,"integrated_fixture":True,
                        "a2_fixture_linked":True,"a6_reservation_released":True,"a10_scoped":True,
                        "artifact_digests":6,"idempotency_lookup":True,"replay":True,"cancel_cross_transport":True,
                        "resource_contract":s["integration"]["resource_contract"],"negative_http_calls":negatives,"negative_mcp_revocation":True,"real_provider_calls":0}))
        finally:
            http.shutdown();http.server_close();thread.join(timeout=10)

if __name__=="__main__":
    asyncio.run(qualify(sys.argv[1]))
