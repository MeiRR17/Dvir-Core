# Snapshot contract v1.0

GET /api/status, same-origin localhost, JSON. Version is schema_version=1.0.
Additive optional fields may be added; incompatible field types or units require
a new version and a coordinated UI change. Refine refuses unsupported versions.
No arbitrary command or general-purpose file access endpoint.

All timestamps are UTC ISO 8601 except resource_history.epoch (Unix seconds).
The envelope at is the collection timestamp, not the timestamp of every saved
record. Cache TTL is 15 seconds; UI refresh is 30 seconds while open.
The provenance object classifies sources as observed, saved, history, mixed,
derived or plan. Saved per-record timestamps take precedence over envelope at.
null means unavailable or not observed, not zero. Empty arrays mean no returned
records; consult available/partial flags and source limits. For source probes
such as Docker, failure must not be displayed as stopped. Evidence and current
state are independent. A past successful HTTP check is not current health.

disk: total, used, free bytes, used+free=total. memory_bytes: physical capacity.
hardware.vm: macOS page categories converted to bytes; they are not a complete
additive RAM accounting. cpu_load: load average, not CPU utilization.
local_services: fixed service key, title, port, observed status and prior
verified_at. registry: stable unique ranks, detection and historical evidence.
projects: saved local Git inventory, at/available/partial, no remote inference.
gateway: bounded historical record aggregates, no live quota or model inference.
agent_deck: managed sessions only. storage: per-target allocated bytes and
scan timestamps; reclaimable bytes unknown unless separately verified.
roadmap: planning baseline, not live assignment or a global completion score.
resource_history: nominally one sample/minute (5 s scheduling tolerance), bounded to 24h; gaps expected. Earlier API observations remain until expiration. CPU utilization uses native Mach tick deltas; memory_free_percent is the memory_pressure diagnostic percentage; swap_used_bytes and disk values are bytes; elapsed_ms is collection wall time.

POST /api/service-action: JSON {action,service}, start/stop allowlist only.
Same-origin fetch metadata, Host, Origin, token and commissioning gate.
Success confirms controller exit; fresh observation still required. No arbitrary
command, image download, volume deletion or remote exposure via this endpoint.
GET /api/control-token: same-origin only. Never store or log the token.

Validation: dashboard/api_contract.py, test_api_contract.py and the browser
regression suite. Rollback: restore previous backend plus previous hashed
Refine index entry together; keep the compatible legacy dashboard available.

POST /api/project-refresh: exactly {"action":"refresh"}. Uses the same origin
and token gates, no user-supplied paths or command strings. Bounded local Git
inventory; concurrent refresh rejected. The existing macOS LaunchAgent lacks
Documents access: real runtime test returned 409 and retained the previous
snapshot. Approved terminal refresh succeeded. No privacy permissions changed.

Optional additive v1.0 fields: process_metrics is a timestamped latest
current-user snapshot (12 CPU/RSS entries each, basename only, no PIDs or
arguments); resource_incidents is a derived list of observed threshold
intervals. collector_cpu_ms in resource_history is collection CPU time
including completed children, excluding startup and persistence. Both
views explicitly label observation age and missing values.

Optional v1.0 storage fields: targets.logical_bytes describes measured logical
size, while bytes remains allocated size. cleanup_review.measurement distinguishes
allocated from logical-duplicates; reclaimable_bytes stays null pending
verified physical reclamation. storage_protection lists excluded targets.
backup_rehearsal is an aggregate same-device test record, not production
backup or destination verification.

Optional v1.0 browser_acceptance field: saved aggregate test evidence for
isolated Playwright and Chrome DevTools, including fixture inspection,
navigation, PNG dimensions and dashboard read-only observation. No screenshot
content, cookies, browser profile data or arbitrary navigation capability
is exposed by the dashboard.

Optional v1.0 code_acceptance field: saved functional test metadata for
Serena, Repomix and Context7; synthetic fixture or public documentation
only. Native tools, source contents and private paths are not exposed.

Optional v1.0 plan_overview field: bounded read-only plan ledger projection,
including project class, plan state, step counts, dependency-ready counts,
review hash consistency and recorded approval scope. No plan ID, text,
reviewer identity, findings or test contents. Approval scope is ledger only;
controller identity is not independently authenticated. Gateway activity
adds recovery_review_required, which requires an overdue explicitly queued
record, matching canonical task identity, available process observation
without a matching worker and an absent/released job lock. This is a review
candidate, not evidence of a stopped provider or authorization to restart.

Optional v1.0 assignment_preview: saved readiness observation of the ten
fixed workstreams, branch and HEAD identity, dependency-ready task IDs and
local reservation IDs. The preview is not live execution authority.

Optional v1.0 semantic_benchmark: saved synthetic Hebrew retrieval metrics,
model digest, dimension, latency, memory diagnostic and post-test loaded
model count. No document contents, queries or personal corpus exposed.

Optional v1.0 pdf_benchmark: saved synthetic text-layer and OCR extraction
error rates, wall latency, language, DPI, source-integrity observation
and explicit scan-without-OCR outcome. No PDF content or private paths.

Optional v1.0 transcription_benchmark: saved synthetic Hebrew voice test
with local MLX model revision, word/character errors, elapsed time,
audio duration, segment count, worker RSS and implementation scope.
No transcript, audio or private recording path exposed.

Optional v1.0 model_runtime: bounded local Ollama tags/ps projection with
installed size, digest, quantization and current loaded size_vram,
context length and idle expiry. Missing API or invalid response remains
unavailable; reported allocation is not total unified memory.
model_lifecycle_evidence records explicit BGE-M3 synthetic warm-up and
observed expiry. No user prompts, arbitrary model loading or forced unload.

POST /api/knowledge-action: same-origin token protected, fixed JSON
actions index (name, base64 content, boolean ocr) or search (query).
Request cap 750 KiB, source cap 512 KiB, strict field and type checks.
Uses isolated local browser corpus, exact BGE-M3 digest and resource gates.
Search returns at most five passages with source hash, label, page,
extraction method, chunk and cosine score. No private text in GET status.
The commissioning runner uses a temporary staged server and corpus.

Knowledge action index accepts optional source_type (document, zotero-csl,
logseq-page), with exact matching file extensions. Existing clients without
source_type remain compatible. Search method zotero-csl:N identifies the
one-based exported record; logseq-page indicates literal page text.
Optional research_import_evidence is aggregate synthetic-format test data
only; no bibliographic metadata or notes are included in GET status.

Optional v1.0 workflow_operations: bounded last ten manual health runs,
timestamps, recorded status, duration and exit code. workflow_retry_evidence
is aggregate synthetic Dagu retry/replay commissioning only.
POST /api/workflow-action accepts exactly {"action":"run","workflow":"dashboard-health"}
under the existing same-origin token gate. The fixed Dagu job checks disk
reserve and local API/workspace health. No commands or schedule parameters,
external accounts, service mutations or automatic retries are accepted.

Optional v1.0 service_diagnostics: local managed-container metadata,
guest memory/CPU, observed memory limit sum, Docker stats and bounded
log keyword counts. Health unavailable for stopped or unchecked containers.
Partial inspection is explicit. No raw logs, host paths or credentials.
