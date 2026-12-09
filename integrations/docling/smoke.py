"""Use the HTML converter on a synthetic local file; no PDF model downloads."""
from tempfile import TemporaryDirectory
from pathlib import Path
from importlib.metadata import version
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
with TemporaryDirectory(prefix="dvir-docling-") as d:
    path=Path(d)/"fixture.html"
    path.write_text("<html><body><h1>Dvir fixture</h1><p>Local document conversion.</p></body></html>")
    converter=DocumentConverter(allowed_formats=[InputFormat.HTML])
    text=converter.convert(path).document.export_to_markdown()
    assert "Dvir fixture" in text and "Local document conversion" in text
    print("Docling",version("docling"),"HTML conversion PASS")
