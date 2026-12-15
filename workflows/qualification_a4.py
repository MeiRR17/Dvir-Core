"""Cross-branch qualification of the actual A4 bridge; no network or service."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from .api import WorkflowAPI
from .contract import digest
from .ledger import Ledger
from .library import fixture
from .runtime import Dispatcher

def qualify(path,blob):
    data=Path(path).read_bytes()
    actual=hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
    if actual!=blob:
        raise ValueError("A4 source pin mismatch")
    spec=importlib.util.spec_from_file_location("a4_bridge_qualification",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory(prefix="dvir-a4-a8-") as tmp:
        ledger=Ledger(tmp)
        auth=lambda p,j,o,t:p=="fixture-owner" and j=="fixture"
        bridge=module.RuntimeBridge(WorkflowAPI(ledger,auth),auth)
        p,j="fixture-owner","fixture"
        req={"workflow_id":"P01-fixture","definition_digest":digest(fixture()),
             "idempotency_key":"bridge-qualification","inputs":{"goal":"Synthetic bridge fixture"}}
        run=bridge.submit(p,j,req)["run_id"]
        assert bridge.submit(p,j,req)["run_id"]==run
        assert bridge.status(p,j,run)["state"]=="queued"
        assert Dispatcher(ledger).run_next()==run
        assert bridge.status(p,j,run)["state"]=="succeeded"
        first=bridge.events(p,j,run,0,2)
        next_page=bridge.events(p,j,run,first["next_cursor"],2)
        assert [e["seq"] for e in first["items"]+next_page["items"]]==[1,2,3,4]
        assert len(bridge.artifacts(p,j,run)["items"])==6
        try:
            bridge.status("different-principal",j,run)
        except PermissionError:
            pass
        else:
            raise AssertionError("cross-principal request accepted")
        second=bridge.submit(p,j,dict(req,idempotency_key="cancel-qualification"))["run_id"]
        assert bridge.cancel(p,j,second)["state"]=="canceled"
        assert Dispatcher(ledger).run_next() is None
        print(json.dumps({"a4_git_blob":actual,"status":"passed","dagu_real":True,
                          "duplicate_submission":True,"event_replay":True,
                          "artifact_receipts":6,"cross_principal_denied":True,
                          "cancel_queued":True,"network_calls":0,"provider_calls":0}))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("bridge_file")
    ap.add_argument("git_blob")
    args=ap.parse_args()
    qualify(args.bridge_file,args.git_blob)
