"""Isolated HTML-only Docling adapter."""
import sys
from pathlib import Path
from docling.document_converter import DocumentConverter
from docling.datamodel.base_models import InputFormat
path=Path(sys.argv[1])
if path.suffix.lower() not in (".html",".htm"):raise ValueError("HTML only")
converter=DocumentConverter(allowed_formats=[InputFormat.HTML])
print(converter.convert(path).document.export_to_markdown())
