import unittest
from api_contract import envelope,validate,REQUIRED
class TestContract(unittest.TestCase):
    def fixture(self):
        d={k: (v[0]() if isinstance(v,tuple) else v()) for k,v in REQUIRED.items()}
        d.update(at="2026-12-09T22:00:00Z",disk={"total":100,"used":60,"free":40},
                 projects={"projects":[]},storage={"targets":[]},registry=[{"rank":1}],
                 local_services=[{"key":"test","port":8767,"status":"unknown"}],
                 gateway=None,knowledge=None,workflow=None,agent_deck=None,container_engine=None,memory_bytes=None,swap=None)
        return d
    def test_envelope(self):
        data=envelope(self.fixture())
        self.assertEqual(data["schema_version"],"1.0")
        self.assertEqual(data["provenance"]["projects"]["kind"],"saved")
        self.assertIsNone(data["gateway"])
    def test_missing_field(self):
        d=self.fixture();del d["hardware"]
        with self.assertRaises(ValueError):envelope(d)
    def test_invalid_values(self):
        d=self.fixture();d["disk"]["used"]=59
        with self.assertRaises(ValueError):envelope(d)
        d=self.fixture();d["local_services"][0]["status"]="maybe healthy"
        with self.assertRaises(ValueError):envelope(d)
    def test_wrong_version(self):
        d=envelope(self.fixture());d["schema_version"]="2.0"
        with self.assertRaises(ValueError):validate(d)
