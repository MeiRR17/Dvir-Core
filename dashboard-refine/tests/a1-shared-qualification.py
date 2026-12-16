"""Qualification launcher only. Imports the exact integrated product server; no custom routes.
No real account, model, provider, credentials or remote listener. Disposable CI.
"""
import json, os, pathlib, secrets, shutil, subprocess, sys, tempfile, threading, time, uuid
A1=pathlib.Path(__file__).resolve().parents[2]
PIN=sys.argv[1]
assert len(PIN)==40 and all(c in "0123456789abcdef" for c in PIN)
assert subprocess.check_output(["git","-C",str(A1),"rev-parse","HEAD"],text=True).strip()==PIN
assert not subprocess.check_output(["git","-C",str(A1),"diff","--name-only","HEAD"],text=True).strip(),"tracked checkout differs from expected revision"
print("Exact integrated checkout:",PIN,flush=True)
A4=A1
assert os.environ.get("CI")=="true"
sys.path[:0]=[str(A4/"dashboard"),str(A4),str(A4/"integrations/mcp"),str(A4/"integrations/portfolio")]
from server import create_server,Handler
from pilot_backend import provision_fixture_grant
from workflows.contract import digest
from workflows.library import fixture
from workflows.ledger import Ledger
from workflows.runtime import Dispatcher
from integrations.portfolio.test_portfolio import catalog

def qualify(case,dagu):
    with tempfile.TemporaryDirectory(prefix="a1-c004-") as d:
        root=pathlib.Path(d); state=root/"runs"; token=secrets.token_hex(32)
        key=str(uuid.uuid4()); goal="Synthetic report"
        definition=fixture(); req={"workflow_id":definition["id"],"workflow_version":definition["version"],
           "definition_digest":digest(definition),"input_digest":digest({"goal":goal}),"idempotency_key":key,"inputs":{"goal":goal}}
        provision_fixture_grant(state,token,req,time.time()+600,integrated=True)
        source=root/"catalog.json";source.write_text(json.dumps(catalog()));source.chmod(0o600)
        server=create_server(0,state,source,"gh:1")
        assert server.RequestHandlerClass is Handler and server.server_address[0]=="127.0.0.1"
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{server.server_port}"
        auth=root/"browser.json"
        auth.write_text(json.dumps({"cookies":[{"name":"dvir_session","value":token,"domain":"127.0.0.1","path":"/","expires":-1,"httpOnly":True,"secure":False,"sameSite":"Strict"}],"origins":[]}));auth.chmod(0o600)
        env={**os.environ,"A1_SHARED_ORIGIN":origin,"A1_SHARED_STORAGE_STATE":str(auth),"A1_SHARED_AUTHORIZED":"synthetic-pilot","A1_SHARED_CASE":case,"A1_SHARED_GOAL":goal,"A1_PLAYWRIGHT":str(A1/"integrations/mcp/node_modules/playwright")}
        p=subprocess.Popen(["node",str(A1/"dashboard-refine/tests/a1-shared-pilot.cjs")],cwd=A1,env=env)
        worker=None;result=[]
        try:
            if case=="success":
                deadline=time.monotonic()+45
                while time.monotonic()<deadline and p.poll() is None:
                    with Ledger(state).connection() as db:
                        row=db.execute("SELECT id FROM runs WHERE request_key=? AND state='queued'",(key,)).fetchone()
                    if row:
                        # Existing A8 dispatcher, one bounded run, not a second scheduler.
                        def run():result.append(Dispatcher(Ledger(state),dagu).run_next())
                        worker=threading.Thread(target=run);worker.start();break
                    time.sleep(.2)
                assert worker is not None,"no accepted run"
            assert p.wait(timeout=150)==0,"browser test failed"
            if worker:
                worker.join(timeout=100);assert not worker.is_alive() and len(result)==1
            with Ledger(state).connection() as db:
                rows=db.execute("SELECT id,state FROM runs").fetchall()
                assert len(rows)==1 and rows[0]["state"]==("succeeded" if case=="success" else "canceled")
                if case=="success":
                    s=Ledger(state).state(rows[0]["id"]);assert s["integration"]["release_state"]=="released"
                    assert s["integration"]["provider_state"]=="completed"
                    assert len(s["nodes"])==6 and all(n["output_digest"]==digest(n["output"]) for n in s["nodes"])
                    assert s["integration"]["resource_contract"]=="a6-canonical-v1"
                assert db.execute("SELECT count(*) FROM leases WHERE state='reserved'").fetchone()[0]==0
                print("PASS one canonical run and zero active reservations",flush=True)
                print("PASS actual A4/A8 SQLite "+case+"; exactly one scoped run; no native inference",flush=True)
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=10)
            if worker and worker.is_alive():worker.join(timeout=100)
            server.shutdown();server.server_close();thread.join(timeout=10)

if __name__=="__main__":
    # Static bundle installed only in disposable checkout, not deployment.
    shutil.copytree(A1/"dashboard-refine/dist",A1/"dashboard/refine",dirs_exist_ok=True)
    for case in ("success","cancel"):qualify(case,sys.argv[2])
