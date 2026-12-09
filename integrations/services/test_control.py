import unittest
from control import build,CATALOG
class TestServiceProfiles(unittest.TestCase):
    def test_all_ports_and_mounts(self):
        for k,c in CATALOG.items():
            d=build(k,"example@sha256:fixture","redis@sha256:fixture",{"secret":"fake","jwt":"fake","encryption":"fake"})
            app=d["services"]["app"]
            self.assertEqual(app["ports"],[f"127.0.0.1:{c['port']}:{c['container_port']}"])
            for s in d["services"].values():
                self.assertEqual(s["restart"],"no")
                self.assertNotIn("privileged",s)
                for v in s.get("volumes",[]):self.assertIn(v.split(":")[0],d["volumes"])
    def test_openwebui_unconnected(self):
        d=build("open-webui","fixture",values={"secret":"fake"})
        self.assertEqual(d["services"]["app"]["environment"]["ENABLE_OLLAMA_API"],"false")

    def test_activepieces_limit(self):
        d=build("activepieces","fixture",values={"encryption":"fake","jwt":"fake"})
        app=d["services"]["app"]
        self.assertEqual(app["mem_limit"],"3g")
        self.assertEqual(app["environment"]["AP_WORKER_CONCURRENCY"],"1")
