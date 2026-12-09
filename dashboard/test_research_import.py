import base64,json,tempfile,unittest
from pathlib import Path
import research_import as r
import knowledge_actions as k
def fake(texts):return [k.pack([1.0]+[0.0]*1023) for _ in texts]
FIXTURE=[{"id":"test","type":"article-journal","title":"<i>מחקר מקומי</i>","author":[{"given":"Test","family":"Author"}],"issued":{"date-parts":[[2026]]},"abstract":"אחזור סמנטי של מסמכים","DOI":"10.0000/example","URL":"https://example.invalid","attachment":"/private/ignored"}]
class ResearchTests(unittest.TestCase):
    def test_csl_fields_and_no_attachment(self):
        text=r.csl(json.dumps(FIXTURE).encode())[0][1]
        for v in ("מחקר מקומי","Test Author","2026","אחזור סמנטי","10.0000/example"):self.assertIn(v,text)
        for v in ("<i>","/private/","https://"):self.assertNotIn(v,text)
    def test_invalid_csl(self):
        for data in ({},[],[{}],[{"title":"x","author":"bad"}],[{"title":"x"}]*33):
            with self.assertRaises(ValueError):r.csl(json.dumps(data).encode())
    def test_source_type_strict(self):
        d={"action":"index","name":"library.json","content":base64.b64encode(json.dumps(FIXTURE).encode()).decode(),"ocr":False,"source_type":"zotero-csl"}
        self.assertEqual(k.parse(json.dumps(d))[-1],"zotero-csl")
        for change in ({"source_type":"document"},{"source_type":"logseq-page"},{"name":"x.md"},{"source_type":"arbitrary"}):
            with self.assertRaises(ValueError):k.parse(json.dumps({**d,**change}))
    def test_import_and_reopen(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
            root=Path(tmp)/"index"
            raw=json.dumps(FIXTURE).encode()
            result=k.perform(("index","library.json",raw,False,"zotero-csl"),root,fake)
            self.assertEqual(result["documents"],1)
            self.assertTrue(k.perform(("index","renamed.json",raw,False,"zotero-csl"),root,fake)["duplicate"])
            k.perform(("index","page.md","- הערות מחקר [[נושא]] {{embed [[פרטי]]}}".encode(),False,"logseq-page"),root,fake)
            rows=k.perform(("search","מחקר"),root,fake)["results"]
            self.assertEqual({x["method"] for x in rows},{"zotero-csl:1","logseq-page"})
            self.assertTrue(any("{{embed" in x["text"] for x in rows))
