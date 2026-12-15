# A2 CYCLE-001 — isolated adapter candidate (2026-12-15)

Status: partial; C001-B/V0.1 NO-GO. No deployment, no inference, no change
to the production Gateway or shared API. A0 owns integration, A9 independent review.

Baseline: reviewed maintenance c1507142993c258d33cf128c9c29aafbdaf4e04c.
Architecture: bb4294a5ce88521bc92a573196a0d9a920fca15c, PR #31.
Local existing Gateway inspected at 488b065236c0c97663fbb11ef3fa0a2bc366fe53.
The candidate is additive because the maintenance baseline lacks the newer jobs
module. Compose ExistingGateway with the qualified Gateway's runtime/jobs
modules only after A0 reconciles the branches. Do not replace or copy credentials.

## A1/A4/A8 handoff (proposed local contract, not a deployed route)
All caller/project authentication, approval and policy remain outside the candidate
with A0/A4. Do not expose RuntimeAdapter directly to remote clients; UUIDs are
not authorization. Only public/synthetic consultations, no project execution.
The controller must resolve authorized project/worker and principal before use.

- capabilities(): transport and unsupported capabilities.
- create_session(provider, scope, effort) -> Core session UUID; no inference.
- list_sessions() -> local owned records (filter at the authorized boundary).
- start_turn(session, prompt, reason, idempotency_key) -> turn record.
- resume(session, prompt, reason, idempotency_key) -> same session, new turn;
  requires prior completed, model-verified native session; no model substitution.
- status/reconcile(session) -> {session, turn}; provider observation, not a heartbeat.
- events(session, cursor) -> {events, next_cursor}; durable observed state
  transitions, not a complete provider transcript or provider event stream.
- output(session, offset) -> existing bounded gateway snapshot, not durable event replay.
- cancel(session) -> request only; confirmed cancellation is a later observation.
- close(session) -> closes Core record, does not delete provider history.
- ready_nodes(dependency_map, completed_ids) -> validated preview; no assignments,
  execution or second global scheduler. Existing plan/workspace services own allocation.

Suggested A0-owned API mappings: GET /api/v2/agent-sessions, GET
/api/v2/agent-sessions/{id}, GET /api/v2/agent-sessions/{id}/events?cursor=N,
POST /api/v2/agent-sessions (create), POST /api/v2/agent-sessions/{id}/turns
(start/resume, explicitly supplied idempotency key), POST
/api/v2/agent-sessions/{id}/cancel. These are proposals only; v1 unchanged.
Do not bind live mutations until A0/A4/A9 approve the actual route, principal,
scope, quotas, evidence and local worker policy. A8 should compile dependency-ready
nodes via its existing workflow contract, not call the ledger as a scheduler.
Unknown dispatch is not retried; a crashed dispatch ages into outcome_unknown,
which requires manual reconciliation. Terminal exact-model results only can resume.
SQLite single local writer, no raw prompts stored in ledger (digest only);
gateway output stays in private existing state. No secrets or private inventory here.
Provider event replay, distributed fencing, project execution sandbox and native
App Server inference adapter remain unqualified. Do not deploy.

## Candidate pins
- Paseo v0.21.5, commit 64cadf189b75995e11d61016ea9b2ec940967a97,
  Apache-2.0 except third-party notices. SDK @getpaseo/client, CLI
  @getpaseo/cli, daemon WebSocket and MCP adapter. Native Codex App Server;
  Claude Agent SDK path requires separate entitlement/policy evidence.
- Happy original CLI cli-1.2.5, commit 4beb3543cfdeb507be838016996f7a0f65cf7b49,
  MIT project; upstream native CLI wrapper and encrypted relay. Not Happy Agent.
- npm registry exact-version integrity metadata read for both; no install,
  build or executable launch of these candidates. Both need identical task and
  reconnect/interrupt tests after billing, dependency/relay and authorization gates.
- No claim of compatibility based solely on login or source license.
- Direct existing Gateway remains fallback pending empirical selection.

## Executed on authorized Mac, Python 3.11
- Existing budget_policy.py: 8 tests passed.
- Existing test_step_workspace.py: 1 passed (real isolated Git checkout).
- Existing test_task_security.py: 5 passed (real owned-child cancellation).
- Existing test_worker_observation.py: 4 passed (real lock held/released).
- Candidate test_a2_runtime_adapter.py: 14 passed, including synthetic
  same-session two-turn continuation, restart, durable events, duplicate submission,
  model/session mismatch, cancellation distinction, stale dispatch, DAG failures,
  and two real isolated temporary Git worktrees. Fixture provider, not live inference.
- Real ExistingGateway composition in temporary ledger: both providers denied
  before submit because current billing evidence is not fresh, no job created.
- Native CLI versions confirmed: Codex 0.175.0, Claude Code 2.1.341.
  Subscription authentication present; live account-side billing switches
  not independently verified. No current numeric Claude quota claimed.
- Native Codex app-server generate-json-schema: 333 schemas; inspected thread/start,
  thread/read, thread/resume, turn/start, turn/interrupt. Actual isolated native
  App Server test: initialize, inference RPC denial, empty thread create/read passed;
  empty thread resume rejected (exit 2). No prompt sent, no inference.
  This probe does not constitute a complete Codex App Server execution adapter.
- No real provider task, real Android session, relay pairing, source mirror,
  live billing evidence, or final Paseo/Happy decision at this checkpoint.

Next: obtain fresh official account-side billing evidence; A10 coordinate source
mirror; A0/A9 review exact candidate and isolation; qualify both candidates on
identical disposable fixture; then actual same-thread task and mobile recovery.
No new paid APIs, no silent fallback, no browser execution, no main merge.
