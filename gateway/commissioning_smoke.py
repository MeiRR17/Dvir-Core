"""Isolated commissioning smoke: starts a real loopback server under a temporary HOME."""
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import select
import subprocess
import sys
import tempfile
import zipfile
from delivery_validator import inspect_archive

WORKER = """
import runtime, plans, dashboard
from evidence_store import EvidenceStore
from evidence_screenshots import archive_png
import base64
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII=")
runtime.setup()
plan=plans.plan_create({"goal":"Synthetic commissioning fixture","steps":[{
"id":"commission-a","action":"Synthetic","dependencies":[],"acceptance_tests":["test"],
"expected_files":[],"rollback":"None"}]}, "fixture-planner","Dvir-Core")
archive=runtime.ROOT/"evidence-artifacts"
archive.mkdir(mode=0o700)
archive_png(archive,EvidenceStore(runtime.ROOT/"evidence.sqlite"),"commission-run","commission-a",
PNG,owner_approved=True,project="Dvir-Core",plan_id=plan["plan_id"])
dashboard.serve(0)
"""

def run_smoke():
    checks=[]
    with tempfile.TemporaryDirectory(prefix="dvir-commission-") as home:
        env={"HOME":home,"PATH":os.defpath,"PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"}
        if sys.platform=="darwin":env["TMPDIR"]=home
        proc=subprocess.Popen([sys.executable,"-s","-c",WORKER],
            cwd=pathlib.Path(__file__).resolve().parent,env=env,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            if not select.select([proc.stdout],[],[],15)[0]:
                raise ValueError("startup_timeout")
            line=proc.stdout.readline(256).decode()
            match=re.fullmatch(r"Dashboard http://127\.0\.0\.1:([0-9]+)\n",line)
            if not match:raise ValueError("startup_failed")
            port=int(match.group(1))
            def request(method,path,body=None,headers=None):
                with_conn=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
                try:
                    with_conn.request(method,path,body=body,headers=headers or {})
                    response=with_conn.getresponse()
                    data=response.read(80*1024*1024+1)
                    if len(data)>80*1024*1024:raise ValueError("response_limit")
                    return response.status,data
                finally:with_conn.close()
            def check(name,condition):
                if not condition:raise ValueError(name)
                checks.append(name)
            status,page=request("GET","/")
            token=re.search(rb'const token="([A-Za-z0-9_-]+)"',page)
            check("loopback_dashboard",status==200 and token is not None and b"Dvir Workflow" in page)
            check("host_guard",request("GET","/snapshot",headers={"Host":"example.invalid"})[0]==403)
            status,raw=request("GET","/snapshot")
            state=json.loads(raw)
            check("synthetic_snapshot",status==200 and len(state["plans"])==1 and
                  state["plans"][0]["project"]=="Dvir-Core" and
                  state["plans"][0]["status"]=="draft" and
                  state["delivery_history"]["state"]=="not_initialized")
            status,raw=request("GET","/menu-summary")
            menu=json.loads(raw)
            check("shared_menu_snapshot",status==200 and menu["service"]=="dvir-workflow"
                  and menu["projects"]==len(state["project_overview"])
                  and menu["recent_screenshots"]==1 and not menu["execution_authorized"])
            body=json.dumps({"project":"Dvir-Core"})
            headers={"Content-Type":"application/json","Origin":"http://127.0.0.1:"+str(port),
                     "X-CSRF":token.group(1).decode()}
            check("csrf_guard",request("POST","/delivery-save",body,{"Content-Type":"application/json"})[0]==403)
            check("origin_guard",request("POST","/delivery-save",body,dict(headers,Origin="https://example.invalid"))[0]==403)
            status,raw=request("POST","/delivery-save",body,headers)
            saved=json.loads(raw)
            check("delivery_saved",status==200 and saved["included_files"]==1 and not saved["delivery_authorized"])
            status,data=request("POST","/delivery-load",json.dumps({"project":"Dvir-Core","delivery_id":saved["delivery_id"]}),headers)
            report=inspect_archive(io.BytesIO(data),saved["sha256"])
            check("stored_zip_reverified",status==200 and report["state"]=="consistent_with_recorded_digests"
                  and report["trusted_digest_matched"] and report["included_files_checked"]==1)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                check("offline_viewer_included",b"Evidence gallery" in z.read("index.html"))
            status,raw=request("GET","/snapshot")
            state=json.loads(raw)
            check("no_execution",status==200 and state["plans"][0]["status"]=="draft" and not state["tasks"])
        finally:
            if proc.poll() is None:proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
            proc.stdout.close()
    return {"state":"synthetic_smoke_passed","checks":checks,"temporary_home":True,
            "actual_owner_mac_commissioned":False,"provider_calls":False,"production_ready":False,
            "execution_authorized":False}

if __name__=="__main__":
    try:print(json.dumps(run_smoke(),indent=2))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        print(json.dumps({"state":"synthetic_smoke_failed","error":type(exc).__name__}))
        raise SystemExit(1)
