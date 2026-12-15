import json
import subprocess
import unittest
import uuid
from capability_registry import Binding, Grant, Router, load_catalog, catalog_summary
from github_metadata import public_repo_metadata
from runtime_bridge import RuntimeBridge

class CatalogTest(unittest.TestCase):
    def test_catalog(self):
        c = load_catalog()
        self.assertGreaterEqual(len(c["integrations"]), 50)
        self.assertTrue(all(not x["enabled"] for x in c["integrations"]))
        self.assertEqual(catalog_summary()["count"], len(c["integrations"]))

    def test_intersection_and_revocation(self):
        grant = [Grant("owner","p","t",frozenset({"github.public_repo_metadata","docs.library.read"}),20)]
        binding = Binding("github.public_repo_metadata",lambda a: a,15,"p")
        other = Binding("docs.library.read",lambda a: a,15,"other")
        clock = [10]
        router = Router(lambda *_: grant[0], {binding.capability:binding,other.capability:other}, lambda:clock[0])
        self.assertEqual(router.list_tools("owner","p","t"), [binding.capability])
        self.assertEqual(router.invoke("owner","p","t",binding.capability,{}),{})
        self.assertEqual(router.list_tools("owner","other","t"), [])
        self.assertEqual(router.list_tools("other","p","t"), [])
        self.assertEqual(router.list_tools("owner","p","other"), [])
        clock[0] = 15
        with self.assertRaises(PermissionError): router.invoke("owner","p","t",binding.capability,{})
        clock[0] = 10
        grant[0] = None
        with self.assertRaises(PermissionError): router.invoke("owner","p","t",binding.capability,{})

    def test_no_bindings_no_access(self):
        router = Router(lambda *_: Grant("owner","p","t",frozenset({"drive.read"}),20),{},lambda:10)
        self.assertEqual(router.list_tools("owner","p","t"), [])

class GithubTest(unittest.TestCase):
    def test_read_projection(self):
        def run(argv, **kwargs):
            self.assertIn("repos/example/project",argv)
            self.assertNotIn("shell",kwargs)
            return subprocess.CompletedProcess(argv,0,json.dumps({"visibility":"public","default_branch":"main","archived":False,"private_extra":"excluded"}),"")
        self.assertEqual(public_repo_metadata("example/project",{},runner=run),{"visibility":"public","default_branch":"main","archived":False})

    def test_denials(self):
        def never(*a,**k): self.fail("unexpected CLI call")
        for repo,args in [("../project",{}),("example/..",{}),("example/project",{"url":"x"})]:
            with self.assertRaises(ValueError): public_repo_metadata(repo,args,runner=never)
        def private(a,**k): return subprocess.CompletedProcess(a,0,'{"visibility":"private"}',"")
        with self.assertRaises(PermissionError): public_repo_metadata("example/project",{},runner=private)

class BridgeTest(unittest.TestCase):
    def test_absent_backend_denied(self):
        b=RuntimeBridge(None,lambda *a:True)
        with self.assertRaises(PermissionError): b.status("owner","p",str(uuid.uuid4()))

    def test_operations_and_bounds(self):
        run=str(uuid.uuid4())
        class Fake:
            def submit(self,*a): return {"run_id":run,"state":"queued"}
            def status(self,*a): return {"state":"running"}
            def events(self,*a): return {"after":a[-2],"limit":a[-1]}
            def artifacts(self,*a): return {"items":[]}
            def cancel(self,*a): return {"state":"cancellation_requested"}
        b=RuntimeBridge(Fake(),lambda principal,project,*_: principal=="owner" and project=="p")
        req={"workflow_id":"fixture","definition_digest":"a"*64,"idempotency_key":"fixture-1","inputs":{}}
        self.assertEqual(b.submit("owner","p",req)["state"],"queued")
        self.assertEqual(b.status("owner","p",run)["state"],"running")
        self.assertEqual(b.events("owner","p",run,2,3)["after"],2)
        self.assertEqual(b.artifacts("owner","p",run)["items"],[])
        self.assertEqual(b.cancel("owner","p",run)["state"],"cancellation_requested")
        with self.assertRaises(PermissionError): b.status("owner","other",run)
        with self.assertRaises(ValueError): b.events("owner","p",run,True,1)
        with self.assertRaises(ValueError): b.artifacts("owner","p",run,0,101)
        with self.assertRaises(ValueError): b.submit("owner","p",{**req,"command":"bad"})
        with self.assertRaises(ValueError): b.cancel("owner","p","not-a-uuid")

if __name__ == "__main__":
    unittest.main()
