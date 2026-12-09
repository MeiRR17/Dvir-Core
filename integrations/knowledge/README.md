# Local knowledge tools
Pinned Python 3.12 environment:
`uv sync --python /opt/homebrew/bin/python3.12 --no-install-project --no-build --locked`.
Run `.venv/bin/python smoke.py` to test synthetic HTML conversion and embedded vector search.
No actual user documents are indexed. Qdrant uses the embedded Python implementation,
not a deployed network server. Serena remains deferred: the pinned release requires
proxy-tools, for which the resolver found no compatible wheel. Docling is separate.
