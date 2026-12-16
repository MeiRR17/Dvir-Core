import json
import tempfile
import unittest
from pathlib import Path
from integrations.portfolio.api import PortfolioAPI, response
from test_portfolio import catalog, row

class PortfolioIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.json"
        self.data=catalog()
        self.data["projects"][0]["repository"]["extra"]="NEVER_EXPOSE"
        self.data["projects"][0]["workflow_refs"][0]["extra"]="NEVER_EXPOSE"
        self.write()
        self.grants={"owner":{"gh:1","gh:2"},"limited":{"gh:1"},"empty":set()}
        self.api=PortfolioAPI(self.path,self.authorize)
    def write(self):
        self.path.write_text(json.dumps(self.data))
        self.path.chmod(0o600)
    def authorize(self,p,project,op,target):
        if op=="portfolio.list":return p in self.grants
        if op=="portfolio.read":return project in self.grants.get(p,set())
        return False
    def test_load_and_select(self):
        status,headers,d=response(self.api,"owner")
        self.assertEqual(status,200)
        self.assertIn("no-store",headers["Cache-Control"])
        self.assertEqual(d["count"],2)
        self.assertEqual(len(d["edges"]),1)
        self.assertNotIn("NEVER_EXPOSE",json.dumps(d))
        code,_,detail=response(self.api,"owner","gh:1")
        self.assertEqual(code,200)
        self.assertFalse(detail["execution_authorized"])
        self.assertEqual(len(detail["edges"]),1)
        self.assertIsNone(detail["project"]["workflow_refs"][0]["version"])
    def test_filter_and_revocation(self):
        d=response(self.api,"limited")[2]
        self.assertEqual(d["count"],1)
        self.assertEqual(d["edges"],[])
        self.assertNotIn("gh:2",json.dumps(d))
        self.assertEqual(response(self.api,"limited","gh:2"),response(self.api,"limited","gh:999"))
        self.grants["owner"].remove("gh:2")
        self.assertEqual(response(self.api,"owner","gh:2")[0],403)
        self.assertEqual(response(self.api,"owner","gh:1")[2]["edges"],[])
    def test_unavailable_not_empty(self):
        self.assertEqual(response(self.api,"empty")[2]["count"],0)
        self.path.unlink()
        self.assertEqual(response(self.api,"owner")[0],503)
        self.assertEqual(response(self.api,None)[0],403)
        self.write()
        self.path.chmod(0o644)
        self.assertEqual(response(self.api,"owner")[0],503)
        self.path.chmod(0o600)
        self.data["edges"][0]["to"]="gh:999"
        self.write()
        self.assertEqual(response(self.api,"owner")[0],503)
    def test_authorizer_failure_denied(self):
        def bad(*args):raise RuntimeError("private")
        self.assertEqual(response(PortfolioAPI(self.path,bad),"owner")[0],403)
        self.assertEqual(response(self.api,"unknown")[0],403)
