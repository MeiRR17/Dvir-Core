import tempfile
import unittest
from pathlib import Path
from resource_registry import empty,load,save,validate
from test_resource_intelligence import fixture

class RegistryTests(unittest.TestCase):
    def test_private_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"registry.json"
            r=fixture()[1];save(p,r)
            self.assertEqual(load(p),r)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
    def test_empty_and_private_fields(self):
        self.assertEqual(validate(empty()),empty())
        r=fixture()[1];r["providers"][0]["credential"]="do not store"
        with self.assertRaises(ValueError):validate(r)
    def test_duplicate_worker(self):
        r=fixture()[1];r["workers"].append(r["workers"][0])
        with self.assertRaises(ValueError):validate(r)
