import tempfile
import time
import unittest
import uuid
from pathlib import Path
from dashboard.resource_final_admission import CanonicalAdmission, NativeGate
from dashboard.resource_admission import AdmissionDenied, FIXTURE_DIGEST
from dashboard.resource_intelligence import VERSION
from workflows.ledger import Ledger
from workflows.library import fixture
from workflows.contract import canonical,digest
from integrations.mcp.pilot_backend import SCHEMA

class CanonicalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(self.tmp.name)
        self.worker={"id":"w","authorized":True,"available":True,"observed_at":time.time(),
            "capabilities":["fixture"],"data_classes":["synthetic"],"disk_free_bytes":100*1024**3,
            "memory_free_percent":90,"cpu_busy_percent":10}
        self.allowed=True
        self.gate=CanonicalAdmission(self.ledger.path,lambda:{"schema_version":VERSION,"workers":[self.worker],
             "providers":[],"approvals":[]},lambda:{"schema_version":"usage.v1","observations":[]},
             lambda op,ctx:self.allowed)
        self.r,self.f,self.e=self.make_run()
    def tearDown(self):self.tmp.cleanup()
    def make_run(self):
        run=self.ledger.submit("fixture-owner","fixture",uuid.uuid4().hex,"Synthetic",fixture(),integrated=True)
        fence,engine=uuid.uuid4().hex,uuid.uuid4().hex
        with self.ledger.tx() as db:
            db.execute(SCHEMA)
            row=db.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
            db.execute("INSERT INTO mcp_pilot_grants VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                (row["request_key"],"0"*64,row["principal"],row["project"],fixture()["id"],fixture()["version"],
                 row["definition_digest"],digest({"goal":row["goal"]}),row["request_digest"],row["goal"],row["definition"],time.time()+600))
            db.execute("UPDATE runs SET state='running',token=?,engine_ref=? WHERE id=?",(fence,engine,run))
        return run,fence,engine
    def reserve(self,r=None):
        with self.ledger.tx() as db:return self.gate.reserve_fixture_in_transaction(db,*(r or (self.r,self.f,self.e)),"w")
    def test_atomic_and_busy(self):
        with self.assertRaises(RuntimeError):
            with self.ledger.tx() as db:
                self.gate.reserve_fixture_in_transaction(db,self.r,self.f,self.e,"w")
                raise RuntimeError("rollback")
        with self.ledger.connection() as db:
            self.assertIsNone(db.execute("SELECT lease_id FROM integration_links WHERE run_id=?",(self.r,)).fetchone()[0])
        self.reserve()
        r=self.make_run()
        with self.assertRaises(AdmissionDenied):self.reserve(r)
        with self.ledger.tx() as db:
            self.assertEqual(self.gate.assert_fixture_in_transaction(db,self.r,self.f,self.e)["provider"],"fixture")
    def test_stale_revoked_and_binding(self):
        self.worker["observed_at"]-=121
        with self.assertRaises(AdmissionDenied):self.reserve()
        self.worker["observed_at"]=time.time()
        self.reserve()
        with self.ledger.tx() as db:
            db.execute("UPDATE mcp_pilot_grants SET revoked=1")
            with self.assertRaises(AdmissionDenied):self.gate.assert_fixture_in_transaction(db,self.r,self.f,self.e)
    def test_unknown_and_verified_terminal(self):
        self.reserve()
        reopened=CanonicalAdmission(self.ledger.path,self.gate.registry,self.gate.usage,self.gate.authorize)
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='outcome_unknown' WHERE id=?",(self.r,))
            self.assertFalse(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
            db.execute("UPDATE runs SET state='canceled' WHERE id=?",(self.r,))
            self.assertFalse(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:False))
            self.assertTrue(reopened.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
        self.assertEqual(reopened.active(),[])
        self.assertEqual(self.reserve(self.make_run())["status"],"reserved")
    def test_cancel_requested_holds(self):
        self.reserve()
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='cancel_requested' WHERE id=?",(self.r,))
            self.assertFalse(self.gate.settle_fixture_in_transaction(db,self.r,self.f,self.e,lambda _:True))
        self.assertEqual(len(self.gate.active()),1)

if __name__=="__main__":unittest.main()
