import unittest
from control import build,CATALOG,LoopbackRedirect,status,start
from unittest.mock import patch
import urllib.request,urllib.error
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

    def test_redirect_scope(self):
        h=LoopbackRedirect(8769)
        req=urllib.request.Request("http://127.0.0.1:8769/")
        allowed=h.redirect_request(req,None,302,"Found",{},"http://127.0.0.1:8769/accounts/login/")
        self.assertEqual(allowed.full_url,"http://127.0.0.1:8769/accounts/login/")
        for url in ("https://example.invalid/","http://127.0.0.1:8768/","http://127.0.0.1:8769@example.invalid/"):
            with self.assertRaises(urllib.error.HTTPError):h.redirect_request(req,None,302,"Found",{},url)
    def test_broker_only_blocks_other_start(self):
        with patch("control.Path.is_file",return_value=True),patch("control.compose",return_value="broker\n"):
            self.assertEqual(status("paperless")["status"],"dependent-running")
        with patch("control.shutil.disk_usage") as disk,patch("control.run"),patch("control.status",return_value={"status":"dependent-running"}),patch("control.compose") as compose:
            disk.return_value.free=100*1024**3
            with self.assertRaises(RuntimeError):start("searxng",installed_only=True)
            compose.assert_not_called()
