import tempfile,unittest
from pathlib import Path
from engine import convert,open_index,index,search,COLLECTION
class TestEngine(unittest.TestCase):
    def test_persistence_and_hebrew_retrieval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); a=p/"a.html"
            a.write_text("<h1>לימוד תורה</h1><p>הלכה ומשנה</p>")
            text=convert(a,"markitdown")
            c=open_index(p/"idx")
            try:
                index(c,text,"a.html")
                index(c,"Docker containers and monitoring","b.txt")
                index(c,text,"a.html")
                self.assertEqual(c.count(COLLECTION,exact=True).count,2)
            finally:c.close()
            c=open_index(p/"idx")
            try:self.assertEqual(search(c,"תורה הלכה")[0]["label"],"a.html")
            finally:c.close()
    def test_reject_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"a.txt").write_text("fixture");(p/"b.txt").symlink_to(p/"a.txt")
            with self.assertRaises(ValueError):convert(p/"b.txt","markitdown")
    def test_docling(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.html";p.write_text("<h1>Dvir fixture</h1><p>Local document.</p>")
            self.assertIn("Dvir fixture",convert(p,"docling"))
