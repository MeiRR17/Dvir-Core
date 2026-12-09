import base64,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import knowledge_actions as k
def fake(texts):return [k.pack([1.0]+[0.0]*1023) for _ in texts]
class KnowledgeActionTests(unittest.TestCase):
    def test_parse_strict(self):
        good={"action":"index","name":"fixture.txt","content":base64.b64encode("שלום".encode()).decode(),"ocr":False}
        self.assertEqual(k.parse(json.dumps(good))[0],"index")
        for change in ({"name":"../private.txt"},{"path":"/"},{"ocr":True},{"content":"not base64"},{"name":"file.exe"}):
            with self.assertRaises(ValueError):k.parse(json.dumps({**good,**change}))
        with self.assertRaises(ValueError):k.parse('{"action":"search","query":"a","query":"b"}')
    def test_persist_dedup_provenance(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d)/"corpus"
            a=k.perform(("index","fixture.txt","שלום תורה".encode(),False),root,fake)
            self.assertFalse(a["duplicate"])
            self.assertTrue(k.perform(("index","other.txt","שלום תורה".encode(),False),root,fake)["duplicate"])
            b=k.perform(("search","תורה"),root,fake)
            self.assertEqual(b["documents"],1);self.assertEqual(b["results"][0]["label"],"fixture.txt")
            self.assertEqual(b["results"][0]["source_sha256"],a["source_sha256"])
    def test_empty_search_no_model(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            with patch.object(k,"embed") as e:
                self.assertEqual(k.perform(("search","fixture"),Path(d)/"corpus",e)["results"],[])
                e.assert_not_called()
    def test_failed_embedding_no_document(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d)/"corpus"
            def fail(t):raise ValueError("fixture")
            with self.assertRaises(ValueError):k.perform(("index","fixture.txt",b"hello",False),root,fail)
            self.assertEqual(k.perform(("search","hello"),root,fake)["documents"],0)
    def test_capacity(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d)/"corpus"
            with patch.object(k,"MAX_DOCS",0):
                with self.assertRaises(ValueError):k.perform(("index","fixture.txt",b"hello",False),root,fake)
    def test_no_path_or_model_override(self):
        for raw in ('{"action":"search","query":"x","url":"http://external.invalid"}','{"action":"search","query":"x","model":"other"}'):
            with self.assertRaises(ValueError):k.parse(raw)
