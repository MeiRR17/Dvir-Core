import tempfile
import unittest
import uuid
import time
from pathlib import Path
from gateway.a2_runtime_adapter import RuntimeAdapter
from gateway.a2_fixture_binding import FixtureBinding
from gateway.test_a2_runtime_adapter import Fixture
from dashboard.resource_intelligence import Router,VERSION
from workflows.ledger import Ledger
from workflows.api import WorkflowAPI
from workflows.library import fixture
from workflows.contract import digest
from integrations.mcp.runtime_bridge import RuntimeBridge

P,J="fixture-owner","fixture"
def evidence():
    now=time.time()
    w={"id":"worker-a","authorized":True,"available":True,"observed_at":now,
       "cpu_busy_percent":20,"memory_free_percent":70,"disk_free_bytes":100*1024**3,
       "capabilities":["coding"],"data_classes":["synthetic"]}
    p={"id":"codex","authorized":True,"auth_mode":"subscription","observed_at":now,
       "billing_observed_at":now,"extra_billing_disabled":True,"quota_pool_id":"codex",
       "capabilities":["coding"],"data_classes":["synthetic"]}
    a={"approved":True,"project":J,"worker":"worker-a","provider":"codex","capability":"coding",
       "data_class":"synthetic","expires_at":now+900,"extra_spend_usd":0}
    r={"schema_version":VERSION,"workers":[w],"providers":[p],"approvals":[a]}
    u={"schema_version":"usage.v1","observations":[{"provider":"codex","scope":"account","source":"codex_app_server",
       "quota_pool_id":"codex","metric":"used_percent","unit":"percent","evidence":"quota","observed_at":now,
       "window_minutes":m,"window_end":now+900,"value":25} for m in (300,10080)]}
    return r,u

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name);self.allowed=True
        self.ledger=Ledger(self.root/"workflow")
        self.provider=Fixture()
        self.adapter=RuntimeAdapter(self.root/"sessions",self.provider)
        self.router=Router(self.root/"lease.sqlite")
        self.auth=lambda p,j,o,t:(p,j)==(P,J) and self.allowed
        self.stop=lambda p,j,o,t:(p,j)==(P,J)
        self.api=RuntimeBridge(WorkflowAPI(self.ledger,self.auth),self.auth)
        self.b=FixtureBinding(self.ledger,self.adapter,self.router,self.auth,self.stop)
        self.registry,self.usage=evidence()
    def tearDown(self):self.router.close();self.tmp.cleanup()
    def claim(self,key):
        req={"workflow_id":"P01-fixture","definition_digest":digest(fixture()),
             "idempotency_key":key,"inputs":{"goal":"bounded fixture"}}
        rid=self.api.submit(P,J,req)["run_id"]
        self.assertEqual(self.api.submit(P,J,req)["run_id"],rid)
        token=uuid.uuid4().hex
        # Simulate a fenced A8 worker claim; this is not a real provider/Dagu action.
        with self.ledger.tx() as db:
            db.execute("UPDATE runs SET state='running',token=? WHERE id=?",(token,rid))
            db.execute("UPDATE nodes SET state='running',attempts=1 WHERE run_id=? AND id='plan'",(rid,))
        return rid,token
    def bind(self,r,t):
        return self.b.bind(P,J,r,t,"plan",1,self.registry,self.usage)
    def turn(self,r,t,prompt,idem,**kw):
        return self.b.turn(P,J,r,t,prompt,idem,self.registry,self.usage,**kw)
    def complete(self,t):
        self.provider.records[t["task"]]["status"]="completed"
    def test_two_turns_reopen_and_replay(self):
        r,t=self.claim("one");b=self.bind(r,t)
        self.assertEqual(self.bind(r,t)["session"],b["session"])
        x=self.turn(r,t,"first","first")
        self.assertEqual(self.turn(r,t,"first","first")["id"],x["id"])
        self.complete(x);s=self.b.observe(P,J,r,t)["turn"]
        self.adapter=RuntimeAdapter(self.root/"sessions",self.provider)
        self.b=FixtureBinding(self.ledger,self.adapter,self.router,self.auth,self.stop)
        y=self.turn(r,t,"followup","second",resume=True)
        self.complete(y);v=self.b.observe(P,J,r,t)["turn"]
        self.assertEqual(s["native_session"],v["native_session"])
        self.assertEqual(self.provider.calls,[None,x["task"]])
        page=self.api.events(P,J,r,0,2)
        tail=self.api.events(P,J,r,page["next_cursor"],100)
        self.assertTrue(any(e["kind"]=="agent_state" and e["payload"]["state"]=="completed" for e in tail["items"]))
        self.assertEqual(len({e["seq"] for e in page["items"]+tail["items"]}),len(page["items"]+tail["items"]))
        self.assertTrue(self.b.release(P,J,r,t))
    def test_one_lease_and_revoked_cancel(self):
        r,t=self.claim("one");self.bind(r,t)
        x=self.turn(r,t,"first","first")
        r2,t2=self.claim("two")
        with self.assertRaises(PermissionError):self.bind(r2,t2)
        self.allowed=False
        with self.assertRaises(PermissionError):self.turn(r,t,"new","two")
        self.assertEqual(self.b.cancel(P,J,r,t)["status"],"cancellation_requested")
        self.assertFalse(self.b.release(P,J,r,t))
        self.provider.records[x["task"]]["status"]="cancelled"
        self.assertTrue(self.b.release(P,J,r,t))
        self.allowed=True;self.bind(r2,t2)
    def test_unknown_retains_lease(self):
        r,t=self.claim("one");self.bind(r,t);self.provider.fail=True
        with self.assertRaises(TimeoutError):self.turn(r,t,"first","first")
        self.assertEqual(self.b.observe(P,J,r,t)["turn"]["status"],"outcome_unknown")
        self.assertFalse(self.b.release(P,J,r,t))
        r2,t2=self.claim("two")
        with self.assertRaises(PermissionError):self.bind(r2,t2)
        self.assertEqual(len(self.provider.calls),1)
    def test_denials(self):
        r,t=self.claim("one")
        with self.assertRaises(PermissionError):self.bind(r,uuid.uuid4().hex)
        with self.assertRaises(PermissionError):self.b.bind("other",J,r,t,"plan",1,self.registry,self.usage)
        self.registry["providers"][0]["extra_billing_disabled"]=False
        with self.assertRaises(PermissionError):self.bind(r,t)
        self.assertEqual(self.provider.calls,[])
    def test_fresh_evidence_and_exact_turn_authorization(self):
        r,t=self.claim("one");self.bind(r,t)
        self.registry["providers"][0]["billing_observed_at"]=0
        with self.assertRaises(PermissionError):self.turn(r,t,"first","first")
        self.registry,self.usage=evidence()
        captured=[]
        def auth(p,j,o,target):
            captured.append(target)
            return o!="turn"
        self.b.authorize=auth
        with self.assertRaises(PermissionError):self.turn(r,t,"first","first")
        self.assertEqual(len(captured[-1]["turn_digest"]),64)
        self.assertEqual(captured[-1]["idempotency_key"],"first")
        self.assertFalse(self.provider.calls)
    def test_native_backend_refused(self):
        self.provider.capabilities=lambda:{"fixture":False}
        with self.assertRaises(PermissionError):FixtureBinding(self.ledger,self.adapter,self.router,self.auth,self.stop)

if __name__=="__main__":unittest.main()
