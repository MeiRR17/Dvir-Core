"""Actual A8 API -> ledger -> Dagu -> Snakemake -> verified receipt."""
import copy
import os
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch
from workflows.api import WorkflowAPI
from workflows.contract import digest
from workflows.ledger import Ledger
from workflows.library import research_fixture, RESEARCH_GOAL
from workflows.runtime import Dispatcher, compile_dag, execute_step, BLOCKED
from integrations.research.workflow_action import verify_receipt

class ResearchWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(self.tmp.name)
        self.api=WorkflowAPI(self.ledger,lambda p,j,o,t:p=="fixture-owner" and j=="fixture")
        self.d=research_fixture()
        self.req={"workflow_id":self.d["id"],"definition_digest":digest(self.d),
                  "idempotency_key":"research-fixture","inputs":{"goal":RESEARCH_GOAL}}
    def tearDown(self):
        self.tmp.cleanup()
    def submit(self,req=None):
        return self.api.submit("fixture-owner","fixture",req or self.req)["run_id"]
    def test_fixed_scope_and_identity(self):
        r=self.submit()
        self.assertEqual(self.submit(),r)
        self.assertTrue(self.api.graph("fixture-owner","fixture",self.d["id"])["executable"])
        for req in (dict(self.req,definition_digest="0"*64),dict(self.req,workflow_id="P04"),
                    dict(self.req,inputs={"goal":"arbitrary path /private"})):
            with self.assertRaises(PermissionError): self.submit(req)
        with self.assertRaises(PermissionError):
            self.api.submit("other","fixture",self.req)
        with self.assertRaises(PermissionError):
            self.ledger.submit("fixture-owner","fixture","bad",RESEARCH_GOAL,
                               dict(self.d,version="1.0.1"))
        with self.assertRaises(ValueError):
            self.submit(dict(self.req,inputs={"goal":RESEARCH_GOAL,"path":"/tmp"}))
    def test_fenced_action(self):
        r=self.submit()
        with patch("integrations.research.workflow_action.execute") as action:
            self.assertEqual(execute_step(self.ledger,r,uuid.uuid4().hex,"verify"),BLOCKED)
            action.assert_not_called()
    def test_false_engine_success(self):
        r=self.submit()
        Dispatcher(self.ledger,"/usr/bin/true").run_next()
        self.assertEqual(self.ledger.state(r)["state"],"failed")
    def test_real_dagu_and_snakemake(self):
        dagu=os.environ.get("DVIR_TEST_DAGU")
        if not dagu or not Path(dagu).is_file():
            self.fail("real Dagu required for this qualification")
        r=self.submit()
        self.assertEqual(Dispatcher(self.ledger,dagu).run_next(),r)
        s=self.api.status("fixture-owner","fixture",r)
        self.assertEqual(s["state"],"succeeded",s["reason"])
        self.assertEqual([n["attempts"] for n in s["nodes"]],[1,1])
        receipt=s["nodes"][-1]["output"]
        a=receipt["artifact"]
        self.assertEqual(receipt["sha256"],digest(a))
        self.assertTrue(verify_receipt(a,run_id=r,definition_digest=digest(self.d)))
        self.assertEqual(len(a["files"]),11)
        self.assertEqual(a["evidence"]["independent_review"],"pending")
        self.assertEqual(a["evidence"]["exit_status"],0)
        self.assertEqual(len(self.api.artifacts("fixture-owner","fixture",r)["items"]),2)
        ev=self.api.events("fixture-owner","fixture",r,0,100)["items"]
        self.assertEqual([x["seq"] for x in ev],list(range(1,len(ev)+1)))
        self.assertEqual(self.submit(),r)
        self.assertIsNone(Dispatcher(Ledger(self.tmp.name),dagu).run_next())
        self.assertEqual(self.api.status("fixture-owner","fixture",r)["nodes"][-1]["output"],receipt)
        altered=copy.deepcopy(a)
        altered["files"]["report.md"]["content"]+="tampered"
        with self.assertRaises(ValueError):
            verify_receipt(altered,run_id=r,definition_digest=digest(self.d))
        with self.assertRaises(ValueError):
            verify_receipt(a,run_id=str(uuid.uuid4()),definition_digest=digest(self.d))
        altered=copy.deepcopy(a);altered["evidence"]["independent_review"]="approved"
        with self.assertRaises(ValueError):
            verify_receipt(altered,run_id=r,definition_digest=digest(self.d))
        import json
        target=os.environ.get("DVIR_RESEARCH_RECEIPT")
        if target:
            Path(target).write_text(json.dumps({"run":s,"receipt":receipt,"events":ev},indent=2)+"\n")
        print("P04 real Dagu + Snakemake: verified 11 files; 5 repeat artifacts; A9 review pending")

if __name__=="__main__":
    unittest.main()
