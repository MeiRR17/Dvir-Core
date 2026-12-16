"""Exact checkout browser qualification: actual product or A5 protected generation.
Only disposable CI, synthetic scoped fixture grants, existing A8 dispatcher.
"""
import json, os, pathlib, secrets, shutil, sqlite3, subprocess, sys, tempfile, threading, time, uuid
ROOT=pathlib.Path(__file__).resolve().parents[2]
PIN=sys.argv[1]
DAGU=str(pathlib.Path(sys.argv[2]).resolve(strict=True))
TARGET=sys.argv[3]
assert os.environ.get("CI")=="true"
assert TARGET in ("product","preview")
assert len(PIN)==40 and all(c in "0123456789abcdef" for c in PIN)
assert subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()==PIN
assert not subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain","--untracked-files=no"],text=True).strip(),"tracked source is dirty"
print("Exact integrated checkout:",PIN,"target:",TARGET,flush=True)
sys.path[:0]=[str(ROOT/"dashboard"),str(ROOT),str(ROOT/"integrations/mcp")]
from workflows.contract import digest
from workflows.ledger import Ledger

def child_env(home,tmp,source):
    return {"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(home),"TMPDIR":str(tmp),
            "PYTHONDONTWRITEBYTECODE":"1","PYTHONPATH":str(source),"CI":"true"}

def db_rows(state,query):
    with sqlite3.connect(str(Ledger(state).path),timeout=5) as db:
        return db.execute(query).fetchall()

def browser(case,source,session,origin,auth):
    state=session/"runs"
    env={**os.environ,"A1_SHARED_ORIGIN":origin,"A1_SHARED_STORAGE_STATE":str(auth),
         "A1_SHARED_AUTHORIZED":"synthetic-pilot","A1_SHARED_CASE":case,"A1_SHARED_GOAL":"Synthetic report",
         "A1_PLAYWRIGHT":str(ROOT/"integrations/mcp/node_modules/playwright")}
    p=subprocess.Popen(["node",str(ROOT/"dashboard-refine/tests/a1-shared-pilot.cjs")],cwd=ROOT,env=env)
    worker=None
    try:
        if case=="success":
            deadline=time.monotonic()+45
            while time.monotonic()<deadline and p.poll() is None:
                if db_rows(state,"SELECT id FROM runs WHERE state='queued'"):
                    # Run the existing A8 CLI from the very same source tree/generation.
                    worker=subprocess.Popen([sys.executable,"-m","workflows.cli","dispatch",str(state),"--dagu",DAGU],
                        cwd=source,env=child_env(session/"home",session/"tmp",source),
                        stdin=subprocess.DEVNULL)
                    break
                time.sleep(.1)
            assert worker is not None,"no accepted run"
            assert worker.wait(timeout=100)==0,"authoritative dispatcher failed"
            print("Dispatcher completed; ledger states:",db_rows(state,"SELECT state FROM runs"),flush=True)
        assert p.wait(timeout=150)==0,"browser test failed"
        rows=db_rows(state,"SELECT id,state FROM runs")
        assert len(rows)==1 and rows[0][1]==("succeeded" if case=="success" else "canceled")
        if case=="success":
            s=Ledger(state).state(rows[0][0])
            assert s["integration"]["release_state"]=="released"
            assert s["integration"]["provider_state"]=="completed"
            assert s["integration"]["resource_contract"]=="a6-canonical-v1"
            assert len(s["nodes"])==6 and all(n["output_digest"]==digest(n["output"]) for n in s["nodes"])
        assert db_rows(state,"SELECT count(*) FROM leases WHERE state='reserved'")==[(0,)]
        print("PASS",TARGET,case,"one canonical run, zero active reservations, no native inference",flush=True)
    finally:
        if p.poll() is None:p.terminate();p.wait(timeout=10)
        # Do not forcibly terminate a possibly active engine; Dispatcher owns child cleanup.
        if worker and worker.poll() is None:worker.wait(timeout=120)

def product(case):
    from server import create_server,Handler
    from pilot_backend import provision_fixture_grant
    from workflows.library import fixture
    from integrations.portfolio.test_portfolio import catalog
    with tempfile.TemporaryDirectory(prefix="a1-c005-") as d:
        session=pathlib.Path(d); state=session/"runs"; token=secrets.token_hex(32)
        for name in ("home","tmp"):(session/name).mkdir(mode=0o700)
        definition=fixture();goal="Synthetic report"
        req={"workflow_id":definition["id"],"workflow_version":definition["version"],
             "definition_digest":digest(definition),"input_digest":digest({"goal":goal}),
             "idempotency_key":str(uuid.uuid4()),"inputs":{"goal":goal}}
        provision_fixture_grant(state,token,req,time.time()+600,integrated=True)
        cat=session/"catalog.json";cat.write_text(json.dumps(catalog()));cat.chmod(0o600)
        server=create_server(0,state,cat,"gh:1")
        assert server.RequestHandlerClass is Handler and server.server_address[0]=="127.0.0.1"
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        auth=session/"browser.json"
        auth.write_text(json.dumps({"cookies":[{"name":"dvir_session","value":token,"domain":"127.0.0.1",
            "path":"/","expires":-1,"httpOnly":True,"secure":False,"sameSite":"Strict"}],"origins":[]}));auth.chmod(0o600)
        try:browser(case,ROOT,session,f"http://127.0.0.1:{server.server_port}",auth)
        finally:server.shutdown();server.server_close();thread.join(timeout=10)

def preview(case):
    # A5 public CLI performs exact commit/blob/manifest verification and health-before-selection.
    with tempfile.TemporaryDirectory(prefix="a1-c005-preview-") as d:
        root=pathlib.Path(d)/"dvir-preview-a1"
        cli=[sys.executable,str(ROOT/"planning/protected_preview.py")]
        env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"}
        subprocess.run(cli+["init",str(root)],check=True,env=env,timeout=30)
        subprocess.run(cli+["prepare",str(root),"--source",str(ROOT),"--commit",PIN],check=True,env=env,timeout=120)
        pointer=json.loads(subprocess.check_output(cli+["recover",str(root),"--commit",PIN],env=env,timeout=30))
        source=root/pointer["generation"]
        assert pointer["commit"]==PIN and source.is_dir()
        server=subprocess.Popen(cli+["serve",str(root),"--commit",PIN],env=env,stdout=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+30
            ready=[]
            while time.monotonic()<deadline and server.poll() is None:
                ready=list(root.glob("session-*/ready.json"))
                if ready:break
                time.sleep(.1)
            assert len(ready)==1,"protected preview readiness missing"
            info=json.loads(ready[0].read_text())
            assert info["commit"]==PIN and info["origin"].startswith("http://127.0.0.1:")
            session=ready[0].parent;auth=pathlib.Path(info["storage_state"])
            assert auth==session/"browser.json"
            print("PASS A5 protected preview exact generation and private handoff",flush=True)
            browser(case,source,session,info["origin"],auth)
        finally:
            if server.poll() is None:server.terminate();server.wait(timeout=15)

if __name__=="__main__":
    # Direct product requires built files installed before create_server. A5 instead stages dist
    # itself with its manifest, from the same build. Do not copy over a selected generation.
    assert (ROOT/"dashboard-refine/dist/index.html").is_file()
    if TARGET=="product":
        shutil.copytree(ROOT/"dashboard-refine/dist",ROOT/"dashboard/refine",dirs_exist_ok=True)
    for case in ("success","cancel"):
        (product if TARGET=="product" else preview)(case)
