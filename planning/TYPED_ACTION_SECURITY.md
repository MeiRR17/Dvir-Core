# Typed-action security review (A9-02)
Scope: loopback dashboard service actions and project refresh, four fixed
productivity readers, Gateway-owned task records and cooperative cancellation.
This is a local application boundary review, not a penetration test or an
OS sandbox. Existing original terminal connector has separate broader
authorized shell capabilities; this review does not attest those capabilities.

## Verified
- HTTP controls: exact Host, Origin, Sec-Fetch-Site, token and JSON type;
  bounded body, duplicate headers/JSON keys, transfer encoding rejection;
  commissioning record must match service, port and valid past timestamp.
  Three real negative HTTP requests rejected without executing an action.
- Controller: dedicated Docker context, fixed key/action and loopback
  verification; no caller command; competing service gate. No live stop/start
  executed in this round.
- Project refresh: fixed path, lock, saved snapshot retained on macOS TCC denial.
- Productivity: fixed localhost URL, redirect refusal, aggregate projections,
  rank and argument allowlist; both Gateway catalogs commissioned earlier.
- Task records: canonical UUID, matching record identity, regular owned file,
  symlink refusal, bounded read and atomic random-temp replacement.
- Cancellation: cooperative per-task marker, no PID read from saved metadata,
  symlink refusal. Two actual synthetic child processes tested; only owned
  child stopped and independent child stayed alive. No provider inference.
- Logs/evidence: no request body or token printed by dashboard handlers;
  task records remain private local data. No provider credentials extracted.

## Remaining boundaries
- Full permission and authorization review of original terminal tools, planner
  approvals, and provider CLI file-access boundaries not completed.
- Cooperative cancellation does not prove recovery of every crashed or
  orphaned worker; task ownership across projects and lifecycle UI pending.
- Same-user hostile processes are outside the loopback/token trust boundary.
- Saved commissioning evidence is not live service readiness.
- No direct ChatGPT discovery changes or billing changes.

Gateway commit b8da894; dashboard commit f5ab741. Scope tests passed;
A9-02 remains partial until remaining authorization review is resolved.

## Plan ledger and worker recovery observation
Gateway commits 8686c7a and 0bbaa76 add:
- Bounded regular-file reads, matching plan ID and immutable plan hash,
  matching accepted independent review hash, exact step IDs and valid states,
  no-follow locks and atomic random-temp writes.
- New approvals explicitly carry approval_scope=ledger_only. Reviewer and
  authorization notes are trusted-controller assertions, not independently
  authenticated human identities or permissions to execute commands.
- Blocked plans cannot claim new steps, but previously running sibling
  steps can finish recording evidence without unblocking the plan.
- New queued jobs carry execution_kind=queued_worker; synchronous turns
  are distinguished. Read-only job-lock observations distinguish held
  locks, grace period, overdue unconfirmed and recovery-review-required.
  A lock is evidence, not proof of provider liveness. No automatic
  restart, cancellation, process termination or status rewrite occurs.
- Ten added tests passed, including an actual synthetic subprocess holding
  and releasing a job lock. All 30 Gateway regression tests passed in
  the isolated branch and active branch. Active history returned 17 records.

Remaining: authenticated controller identity/authorization beyond the
existing local trust boundary, original terminal scope review, provider
file-access isolation, recovery execution and project-specific lifecycle UI.
No provider calls or billing changes made.

## Dashboard plan and recovery projection
Plan records are read through bounded owned-regular-file/no-follow reads,
with identity, plan hash, step structure, dependency ordering and recorded
accepted-review hash checks. The API exposes only project class, aggregate
states, step counts and timestamps; no identifiers, findings, arbitrary
project names or execution authority. Seven existing records passed the
projection (three completed, four changes_required). Recovery observations
add a candidate count only for overdue queued workers lacking both process
observation and a held job lock; missing process evidence is not classified
as a recovery candidate. The dashboard provides no execution/retry controls.
Six additional backend tests and actual browser ledger/filter tests passed.

## Workstream assignment reservations
The local assignment ledger is restricted to fixed Dvir-Core workstreams and
existing roadmap IDs. Reservation checks dependency acceptance, task ownership,
exact Git top-level/common-dir/branch/HEAD, and a serialized conflict gate.
Release checks the recorded task, owner and HEAD. No Git writes, provider
calls, subprocess launch of agents or execution authorization follow from a
reservation. Five tests passed, including two real temporary Git worktrees,
wrong-owner, unmet-dependency, detached-HEAD, stale-HEAD and release checks.
Live preview checked all ten configured worktrees; no production reservation
was created. The preview is saved metadata, not a persistent Git lock.
Actual project execution and A2-05 remain outside this acceptance scope.

## Browser knowledge action
Same-origin POST with token, strict JSON, duplicate-field rejection,
fixed size caps and exact action schemas. Browser-selected bytes only,
no caller path or endpoint. SQLite corpus is private and bounded; exact
model digest and idle/resource gates, no generation or pull. Temporary
PDF extraction and source hash/page provenance. Browser commissioning
verified TXT and PDF ingestion, deduplication, semantic retrieval,
path-field refusal and missing-token refusal with real local embeddings.
Production corpus not used in the test. Same-user processes remain
outside this trust boundary; no independent authorization audit,
application-layer encryption or cross-device access is claimed.

## Fixed workflow action
Same-origin token, strict JSON schema and fixed workflow identifier.
Nonblocking owned regular-file lock serializes the adapter; last 20 records
are atomically retained, last ten projected with fixed metadata only.
Dagu executes the fixed two-step check in temporary isolated configuration,
with a 90-second wait and termination of its own process group on timeout.
No arbitrary command parameters, external integrations, or schedule enabled.
A prior running record is marked interrupted on next acquired lock; this
is not proof that all old descendants exited. The timeout process-group
handling is not a general cancellation or process ownership guarantee.
Independent authorization and crash recovery reviews remain pending.

## Managed service diagnostics
Read-only fixed Docker context and typed inspect projection. No arbitrary
container identifiers supplied by clients. Sampled log text is processed
locally into aggregate keyword counts only. No raw logs returned.
Start additionally requires a stopped target, fixed guest memory
budget and host memory diagnostic. Existing account, crash/restart,
production backup and independent authorization reviews remain pending.
