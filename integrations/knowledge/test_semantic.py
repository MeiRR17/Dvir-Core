import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import semantic as s
DIGEST="a"*64
def fake(texts,digest):
    return [[1.0]+[0.0]*1023 for _ in texts],{"fixture":True}
class SemanticTests(unittest.TestCase):
    def test_persistence_and_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c=s.open_index(root,DIGEST)
            try:
                s.put(c,DIGEST,"טקסט בעברית","fixture",fake)
                s.put(c,DIGEST,"טקסט בעברית","fixture",fake)
                self.assertEqual(c.count(s.collection(DIGEST),exact=True).count,1)
            finally:c.close()
            c=s.open_index(root,DIGEST)
            try:self.assertEqual(s.search(c,DIGEST,"שאילתה",embedder=fake)["results"][0]["label"],"fixture")
            finally:c.close()
    def test_reject_invalid_input_before_io(self):
        with patch.object(s,"request") as req:
            for values in ([],[""],["x"*2401],["x"]*33):
                with self.assertRaises(ValueError):s.embed(values,DIGEST)
            req.assert_not_called()
    def test_busy_gate(self):
        with patch.object(s,"request",return_value={"models":[{"name":"busy"}]}):
            with self.assertRaisesRegex(ValueError,"loaded model"):s.resource_gate()
    def test_model_missing_no_pull(self):
        with patch.object(s,"request",return_value={"models":[]}) as req:
            with self.assertRaises(ValueError):s.installed_digest()
            req.assert_called_once_with("/api/tags")
    def test_bad_endpoint(self):
        with self.assertRaises(ValueError):s.request("/api/pull",{})
