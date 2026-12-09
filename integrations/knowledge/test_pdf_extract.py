import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pdf_extract as p
from engine import open_index,index_pdf,search,COLLECTION
class PDFTests(unittest.TestCase):
    def test_reject_symlink_and_non_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();source=root/"source.pdf";source.write_bytes(b"%PDF-1.7")
            link=root/"link.pdf";link.symlink_to(source)
            with self.assertRaises(ValueError):p.read_pdf(link)
            source.write_bytes(b"not PDF")
            with self.assertRaises(ValueError):p.read_pdf(source)
    def test_size_budget(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d).resolve()/"source.pdf";source.write_bytes(b"%PDF-1.7"+"x".encode()*100)
            with patch.object(p,"MAX_BYTES",10):
                with self.assertRaises(ValueError):p.read_pdf(source)
    def test_index_page_provenance_and_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            client=open_index(Path(d)/"index")
            try:
                document={"complete":True,"source_sha256":"a"*64,"pages":[{"page":1,"method":"text-layer","text":"שלום תורה"},{"page":2,"method":"ocr","text":"שלום תורה"}]}
                index_pdf(client,document,"fixture.pdf");index_pdf(client,document,"fixture.pdf")
                self.assertEqual(client.count(COLLECTION,exact=True).count,2)
                rows=search(client,"תורה")
                self.assertEqual({r["page"] for r in rows},{1,2})
                self.assertEqual({r["extraction_method"] for r in rows},{"text-layer","ocr"})
                self.assertTrue(all(r["source_sha256"]=="a"*64 for r in rows))
                with self.assertRaises(ValueError):index_pdf(client,{**document,"complete":False},"fixture")
                self.assertEqual(client.count(COLLECTION,exact=True).count,2)
            finally:client.close()
