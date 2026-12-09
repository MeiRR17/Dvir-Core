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

## PDF extraction and explicit page-aware indexing
Existing Homebrew Poppler and Tesseract (heb+eng language data) are used.
No model downloads. Extract with
`python3 integrations/knowledge/pdf_extract.py FILE.pdf [--ocr]`.
Output includes source SHA-256, page number, extraction method, text and
wall time. OCR is opt-in and used only for pages without visible embedded
text. Input limits: regular nonsymlink PDF, 5 MiB, 20 pages, max 1440 pt
page dimensions, 90-second extraction budget, 180 DPI OCR. Encrypted PDFs
and incomplete results are not ingested. These are application limits,
not an OS-level sandbox or a guarantee against malformed PDF resource use.
For macOS temporary fixtures use canonical /private/tmp paths, not /tmp.
Index with the knowledge interpreter:
`integrations/knowledge/.venv/bin/python integrations/knowledge/engine.py index-pdf FILE.pdf [--ocr]`.
The lexical search results retain page number, source SHA-256 and extraction
method. Page-aware IDs preserve identical text on distinct pages; identical
source/page/chunk indexing is deduplicated. Original files are not modified.
The synthetic benchmark uses Swift/CoreText and existing Pillow in the
Docling environment; run `integrations/docling/.venv/bin/python integrations/knowledge/pdf_benchmark.py`.
A clean Hebrew/English page and its raster-only copy were tested; both
had zero character errors after whitespace/bidi-format normalization.
Complex layouts, tables, handwriting and mixed image/text extraction
are not verified. No private documents were indexed during commissioning.

## Local Hebrew speech transcription
Use `/opt/homebrew/bin/python3.12 integrations/knowledge/transcribe.py FILE`.
The adapter uses the already-installed DvirStudio Python environment
(mlx-whisper 0.4.3) and the exact cached ivrit.ai turbo MLX revision, never
a remote model identifier. Offline flags, local model checks, explicit
audio formats, memory/disk gate, exclusive adapter lock, temporary input
normalization and worker timeout are enforced. Input limit 32 MiB and
120 seconds; Hebrew only. JSON output contains source hash, model/revision,
segment timestamps, text and timing. No transcript is retained automatically.
Run transcription_benchmark.py for a single synthetic macOS Carmit voice
test. Worker peak RSS is not total unified memory including GPU allocation.
The test does not establish natural-speech, noisy-audio or long-form quality.
whisper.cpp is installed but no compatible cached GGML model was identified;
MLX was chosen to avoid another download. No claim of whisper.cpp inference.
The existing Music environment is reused without changing its packages;
environment availability is a dependency. Local parser limits do not
constitute an OS sandbox.

## Local model lifecycle
The AI Models page observes Ollama tags and ps through fixed loopback APIs.
Explicit terminal command `/usr/bin/python3 dashboard/model_lifecycle.py warm`
requests a 30-second idle lease on the exact already-installed BGE-M3 digest,
only when Ollama is idle, disk reserve is at least 80 GiB and the macOS
memory diagnostic is at least 25%. No pull or generation. The fixed
synthetic warm-up submits no user content. `release` observes expiry and
refuses to interfere if the lease changes; it does not force-unload a
model that may be used by another client. `commission` exercises both.
This lock serializes this adapter only; other Ollama clients may race.
The dashboard remains read-only; arbitrary-model controls are not exposed.

## Browser-selected semantic corpus
Open the Knowledge Engine page in the local Refine dashboard. Select an
explicit UTF-8 TXT/MD or PDF file, then click Index selected file. PDF
OCR is opt-in and used only on pages without a visible text layer.
The original file is not retained by this adapter. Extracted text,
source SHA-256, filename, page/method metadata and normalized BGE-M3
embeddings are stored in a private separate SQLite corpus, not the
terminal Qdrant indexes. Identical file bytes deduplicate and retain the
original label. Queries return up to five cosine-ranked passages, not
generated answers or confidence probabilities. No automatic crawl.
Limits: 512 KiB input, 32 chunks per file, 100 documents, 1,000 chunks
total, 300-character query. Exact commissioned local model digest and
resource gates apply; no pull or forced unload. Requests require the
existing same-origin control token and exact typed fields. No arbitrary
file path or model selection. Content is not returned by the ordinary
status snapshot. No cross-device upload or deletion UI is provided.
The browser-selected corpus is private local storage, not encrypted at
the application layer; review sensitive inputs before indexing.
Run planning/knowledge_ui_verify.py after building Refine for actual
browser commissioning with disposable TXT/PDF fixtures and corpus.
No real personal documents are ingested during this test.

## Research exports (Zotero and Logseq)
In Zotero select the desired items, export as CSL JSON, and explicitly
select that file under Zotero CSL JSON export in Knowledge Engine.
Supported fields: title, author, issued year, publication, DOI and abstract.
Up to 32 records subject to the existing 32-chunk/512-KiB file limit.
Metadata is plain text, not verified bibliographic truth. Attachments,
URLs and unselected fields are not followed. Logseq: select a single
Markdown page using Logseq Markdown page. Literal page links and embeds
remain text; no linked pages are fetched. Byte-identical input is
deduplicated, retaining its first label and interpretation. Different
exports of the same publication are not DOI-deduplicated.
Run `python3 planning/research_verify.py` to test two synthetic exported
formats, actual local semantic retrieval and a SQLite backup into a new
temporary private directory, followed by integrity_check and matching
query results. For an actual backup, quiesce the corpus operations and
use SQLite backup API to a separately approved private destination; do
not copy a live DB blindly or overwrite the current corpus. Test restore
into a new directory first. No production backup or native application
export/session was exercised. Zotero and Logseq installations verified
by macOS code-signature checks; no personal libraries read.
