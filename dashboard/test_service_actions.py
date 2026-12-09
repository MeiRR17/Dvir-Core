import unittest
from service_actions import permitted,parse,TOKEN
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
