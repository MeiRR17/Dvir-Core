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
