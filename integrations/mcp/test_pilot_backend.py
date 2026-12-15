"""Real A8 ledger security tests, no provider or remote service."""
import copy
import pathlib
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import uuid

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]))
from workflows.contract import digest
from workflows.library import fixture
from workflows.ledger import Ledger
from workflows.runtime import Dispatcher, execute_step
from pilot_backend import PilotBackend, provision_fixture_grant, revoke_fixture_grant, PRINCIPAL, PROJECT
from runtime_bridge import RuntimeBridge

def request(key="pilot-1",goal="Synthetic approved goal"):
    d=fixture()
    return {"workflow_id":d["id"],"workflow_version":d["version"],
            "definition_digest":digest(d),"input_digest":digest({"goal":goal}),
            "idempotency_key":key,"inputs":{"goal":goal}}

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=self.tmp.name
        self.token=secrets.token_hex(32)
        self.req=request()
        provision_fixture_grant(self.root,self.token,self.req,time.time()+300)
        self.backend=PilotBackend(self.root,self.token)
        self.bridge=RuntimeBridge(self.backend,self.backend.authorize)

    def submit(self):
        return self.bridge.submit(PRINCIPAL,PROJECT,self.req)["run_id"]

    def test_real_ledger_lifecycle(self):
        run=self.submit()
        self.assertEqual(self.submit(),run)
        self.assertEqual(self.bridge.status(PRINCIPAL,PROJECT,run)["state"],"queued")
        page=self.bridge.events(PRINCIPAL,PROJECT,run,0,1)
        self.assertEqual(page["items"][0]["kind"],"submitted")
        self.assertEqual(self.bridge.artifacts(PRINCIPAL,PROJECT,run)["items"],[])
        self.assertEqual(self.bridge.cancel(PRINCIPAL,PROJECT,run)["state"],"canceled")
        self.assertEqual(self.bridge.status(PRINCIPAL,PROJECT,run)["state"],"canceled")
        self.assertEqual(len(self.bridge.events(PRINCIPAL,PROJECT,run,page["next_cursor"])["items"]),1)

    def test_session_wrong_and_cross_identity(self):
        with self.assertRaises(PermissionError): PilotBackend(self.root,secrets.token_hex(32))
        run=self.submit()
        for principal,project in [("other",PROJECT),(PRINCIPAL,"other")]:
            for method,args in [("submit",(self.req,)),("status",(run,)),("events",(run,0,1)),("artifacts",(run,0,1)),("cancel",(run,))]:
                with self.assertRaises(PermissionError): getattr(self.backend,method)(principal,project,*args)

    def test_exact_binding(self):
        for field,value in [("workflow_version","9.9.9"),("workflow_id","P02"),("definition_digest","a"*64),
                            ("input_digest","b"*64),("idempotency_key","unapproved")]:
            with self.assertRaises((PermissionError,ValueError)): self.bridge.submit(PRINCIPAL,PROJECT,{**self.req,field:value})
        changed=request(goal="Different goal with valid digest")
        with self.assertRaises(PermissionError): self.backend.submit(PRINCIPAL,PROJECT,changed)
        old={k:v for k,v in self.req.items() if k not in {"workflow_version","input_digest"}}
        with self.assertRaises(ValueError): self.backend.submit(PRINCIPAL,PROJECT,old)
        self.assertEqual(self.submit(),self.submit())
        with Ledger(self.root).connection() as db: self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0],1)

    def test_session_cannot_read_another_grant(self):
        run=self.submit()
        token=secrets.token_hex(32)
        other=request("other-key")
        provision_fixture_grant(self.root,token,other,time.time()+300)
        b=PilotBackend(self.root,token)
        for method,args in [("status",(run,)),("events",(run,0,1)),("artifacts",(run,0,1)),("cancel",(run,))]:
            with self.assertRaises(PermissionError): getattr(b,method)(PRINCIPAL,PROJECT,*args)
        with self.assertRaises(PermissionError): b.submit(PRINCIPAL,PROJECT,self.req)

    def test_revocation_denies_all_regular_operations(self):
        run=self.submit()
        revoke_fixture_grant(self.root,self.req["idempotency_key"])
        for method,args in [("submit",(self.req,)),("status",(run,)),("events",(run,0,1)),("artifacts",(run,0,1)),("cancel",(run,))]:
            with self.assertRaises(PermissionError): getattr(self.backend,method)(PRINCIPAL,PROJECT,*args)
        self.assertEqual(Ledger(self.root).state(run)["state"],"failed")

    def test_expiry_and_tamper(self):
        run=self.submit()
        with self.assertRaises(sqlite3.IntegrityError):
            with Ledger(self.root).tx() as db:
                db.execute("UPDATE runs SET goal='tampered' WHERE id=?",(run,))
        self.assertEqual(self.backend.status(PRINCIPAL,PROJECT,run)["state"],"queued")
        with Ledger(self.root).tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET expires=0")
        with self.assertRaises(PermissionError): self.backend.submit(PRINCIPAL,PROJECT,self.req)

    def test_revoked_dispatch_never_launches(self):
        run=self.submit()
        revoke_fixture_grant(self.root,self.req["idempotency_key"])
        with patch("workflows.runtime.subprocess.Popen") as launch:
            self.assertIsNone(Dispatcher(Ledger(self.root),"/usr/bin/true").run_next())
            launch.assert_not_called()
        self.assertEqual(Ledger(self.root).state(run)["state"],"failed")

    def test_expired_dispatch_never_launches(self):
        run=self.submit()
        with Ledger(self.root).tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET expires=0")
        with patch("workflows.runtime.subprocess.Popen") as launch:
            with self.assertRaises(sqlite3.IntegrityError):
                Dispatcher(Ledger(self.root),"/usr/bin/true").run_next()
            launch.assert_not_called()
        self.assertEqual(Ledger(self.root).state(run)["state"],"queued")

    def test_revoked_worker_cannot_start_or_commit(self):
        run=self.submit()
        token=uuid.uuid4().hex
        ledger=Ledger(self.root)
        with ledger.tx() as db:
            db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,run))
        revoke_fixture_grant(self.root,self.req["idempotency_key"])
        with self.assertRaises(sqlite3.IntegrityError):
            execute_step(ledger,run,token,"plan")
        self.assertEqual(ledger.state(run)["nodes"][0]["attempts"],0)
        with self.assertRaises(sqlite3.IntegrityError):
            with ledger.tx() as db:
                db.execute("UPDATE nodes SET state='succeeded',output='{}' WHERE run_id=? AND id='plan'",(run,))

    def test_concurrent_replay(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids=list(pool.map(lambda _:self.submit(),range(8)))
        self.assertEqual(len(set(ids)),1)
        with Ledger(self.root).connection() as db: self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0],1)

    def test_direct_unguarded_write_denied(self):
        with self.assertRaises(PermissionError):
            self.backend.ledger.submit(PRINCIPAL,PROJECT,"bypass","Synthetic",fixture())

if __name__=="__main__": unittest.main()
