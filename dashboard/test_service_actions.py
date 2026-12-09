import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from service_actions import permitted,parse,TOKEN,execute
class TestServiceActions(unittest.TestCase):
    def test_same_origin(self):
        h={"Host":"127.0.0.1:8766","Origin":"http://127.0.0.1:8766","Sec-Fetch-Site":"same-origin","Content-Type":"application/json","X-Dvir-Control":TOKEN}
        hosts={"127.0.0.1:8766"}
        self.assertTrue(permitted(h,hosts))
        for k,v in [("Origin","https://external.example"),("X-Dvir-Control","wrong"),("Sec-Fetch-Site","cross-site"),("Host","evil.example")]:
            self.assertFalse(permitted({**h,k:v},hosts))
    def test_allowlist(self):
        self.assertEqual(parse(b'{"action":"stop","service":"searxng"}'),("stop","searxng"))
        for raw in [b'{"action":"delete","service":"searxng"}',b'{"action":"start","service":"../../etc"}',b'{"action":"stop","service":"searxng","command":"sh"}']:
            with self.assertRaises(ValueError):parse(raw)

    def test_nonascii_token(self):
        h={"Host":"127.0.0.1:8766","Origin":"http://127.0.0.1:8766","Sec-Fetch-Site":"same-origin","Content-Type":"application/json","X-Dvir-Control":"é"}
        self.assertFalse(permitted(h,{"127.0.0.1:8766"}))
    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):parse(b'{"action":"stop","action":"start","service":"searxng"}')
    def test_commissioning_gate_and_direct_allowlist(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"searxng";p.mkdir()
            controller=root/"control.py";controller.touch()
            for value in ("null","[]","{}","invalid"):
                (p/"verification.json").write_text(value)
                with patch("service_actions.subprocess.run") as run:
                    self.assertEqual(execute("start","searxng",root,controller)[0],409)
                    run.assert_not_called()
            with patch("service_actions.subprocess.run") as run:
                self.assertEqual(execute("start","../escape",root,controller)[0],400)
                self.assertEqual(execute("shell","searxng",root,controller)[0],400)
                run.assert_not_called()

    def test_ambiguous_http_headers(self):
        from email.message import Message
        h=Message()
        for k,v in {"Host":"127.0.0.1:8766","Origin":"http://127.0.0.1:8766","Sec-Fetch-Site":"same-origin","Content-Type":"application/json","X-Dvir-Control":TOKEN,"Content-Length":"40"}.items():h[k]=v
        self.assertTrue(permitted(h,{"127.0.0.1:8766"}))
        h["Content-Length"]="50"
        self.assertFalse(permitted(h,{"127.0.0.1:8766"}))
        del h["Content-Length"];h["Content-Length"]="40";h["Transfer-Encoding"]="chunked"
        self.assertFalse(permitted(h,{"127.0.0.1:8766"}))
    def test_commissioning_identity(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"searxng";p.mkdir();controller=root/"control.py";controller.touch()
            e={"service":"searxng","status":"http-verified","port":8770,"at":"2026-01-01T00:00:00Z"}
            evidence=p/"verification.json"
            with patch("service_actions.subprocess.run") as run:
                for altered in ({"service":"paperless"},{"port":8769},{"at":"invalid"},{"at":"2999-01-01T00:00:00Z"}):
                    evidence.write_text(json.dumps({**e,**altered}))
                    self.assertEqual(execute("start","searxng",root,controller)[0],409)
                run.assert_not_called()
                evidence.write_text(json.dumps(e));run.return_value.returncode=0
                self.assertEqual(execute("start","searxng",root,controller)[0],200)
                run.assert_called_once()
                evidence.unlink();outside=root/"outside";outside.write_text(json.dumps(e));evidence.symlink_to(outside)
                self.assertEqual(execute("stop","searxng",root,controller)[0],409)
                self.assertEqual(run.call_count,1)
