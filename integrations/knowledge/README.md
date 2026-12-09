# Local knowledge tools
Pinned Python 3.12 environment:
`uv sync --python /opt/homebrew/bin/python3.12 --no-install-project --no-build --locked`.
Run `.venv/bin/python smoke.py` to test synthetic HTML conversion and embedded vector search.
No actual user documents are indexed. Qdrant uses the embedded Python implementation,
not a deployed network server. Serena remains deferred: the pinned release requires
proxy-tools, for which the resolver found no compatible wheel. Docling is separate.

## Local index
Run `.venv/bin/python engine.py index PATH --backend markitdown` for an explicitly
selected UTF-8 TXT/MD/HTML file up to 5 MiB. The Docling backend accepts HTML only
and uses its separately pinned environment. `.venv/bin/python engine.py search
"query"` searches the persistent embedded Qdrant collection using hashed lexical
vectors, not semantic model embeddings. This baseline supports Hebrew text.
Use `engine.py status` to refresh aggregate index counts in the dashboard.
Content and labels are kept in a private local index; only counts are exposed
to the dashboard. Identical converted content is deduplicated by hash. Revisions
are retained. There is no directory crawl, automatic personal-data ingestion,
cloud upload, PDF OCR or model download in this workflow. Search results are
retrieval candidates, not a guarantee of semantic relevance.

## Semantic retrieval
The existing local Ollama bge-m3:latest model produces 1024-dimensional
embeddings. No pulls, remote endpoints or generation. Fixed localhost
API, exact installed digest, idle-model and memory/disk gates; keep_alive=0.
Explicit UTF-8 TXT/MD/HTML input, at most 32 chunks per file. Separate
digest-specific Qdrant collections avoid mixing embedding versions.
Run .venv/bin/python semantic.py index FILE or semantic.py search QUERY.
Only explicitly selected inputs are stored. No automatic directory crawl.
Run semantic_benchmark.py for ten synthetic Hebrew document/query pairs.
The small manually constructed paraphrase set is not a representative
retrieval evaluation. Batch wall and model load latency are measured,
not peak memory or energy; the resource diagnostic is not free RAM.
Temporary benchmark data removed. Idle check is not an exclusive lock
against unrelated Ollama clients. Do not run during other model work.
