# A4 CYCLE-002 — scoped RuntimeBridge pilot

Baseline e9a35dcac650e945e7e45072269c867bd7808bb3; PR #42; A0 coordination #18 comment 7750331125. Exact tested code 814fc1601cc7d9e2e1f1f8e909076c19f8e6d7fb.

## Implemented
- Existing scoped FastMCP stdio entrypoint now supports an explicit isolated pilot mode, with five tools: runtime_submit/status/events/artifacts/cancel. No remote listener, new scheduler, run store or provider/terminal tools. Default scoped catalog and 81-entry registry unchanged. API v1.0 unchanged.
- Actual A8 WorkflowAPI/Ledger and Dagu fixture, not a fake backend. Controller-provisioned random local launch credential hashed in a private SQLite grant, fixed fixture identity/project, exact workflow version, definition digest, canonical input digest and idempotency key. No model-supplied principal, project, token or grant issuance. Complete canonical submission digest passed to RuntimeBridge preflight; authoritative pilot backend validates grant and request in existing A8 write transactions, before and after reads under writer reservation.
- Pilot-only SQLite triggers protect insert, immutable run binding, lease and node acquisition/output commit. Queued revocation marks run failed with evidence; expired admission aborts before launch. Existing Dagu fixture can be canceled through actual MCP.
- Known legacy gateway/mcp_server.py source entrypoint preserves tool names, but six unscoped state/account/provider handlers fail closed; static agent_list remains available. No live installed server changes.
- No shared workflow files edited: A8 owns general authorization, dispatch and worker contract. Coordination posted with A2/A8/A9.

## Exact acceptance evidence
Mac local terminal, isolated git archive of exact tested code 814fc1601cc7d9e2e1f1f8e909076c19f8e6d7fb, existing MCP SDK 1.30.0, Dagu 2.27.0, no installation. Commands: python -m unittest -v test_pilot_backend test_capability_registry test_scoped_tools; python qualification_pilot_mcp.py /opt/homebrew/bin/dagu. Both completed exit 0.

20 unit tests passed (11 new, 9 existing): actual A8 SQLite ledger, concurrent same-key replay, cross-principal/project/session rejection, exact version/definition/input/key, expiry/revocation, immutable run binding, unguarded write denial, revoked/expired dispatch Popen not reached (mock used solely to detect attempted launch), revoked step and receipt commit denial. No test weakening. Initial expanded smoke failed because second MCP client returned text content rather than structuredContent; client decoder corrected and entire suite rerun successfully.

Live local stdio integration output:
```json
{"handshake":true,"protocol":"2025-11-25","tools":5,"dagu_real":true,"persistent_run":true,"duplicate_same_id":true,"event_replay":true,"artifact_receipts":6,"artifact_hashes_verified":true,"queued_cancel":true,"active_cancel":true,"negative_mcp_calls":18,"legacy_denials":6,"reconnect":true,"cross_session_denied":true,"network_calls":0,"provider_calls":0}
```
Actual successful run, monotonic paginated events and recomputed receipt digests; second stdio process reopens persisted run (not a real network disconnect); distinct authenticated local session denied; queued cancellation and active Dagu process cancellation_requested -> canceled after dispatcher returns. Eighteen negative MCP calls, including six legacy denials, separate from unit test count. No native provider call or network endpoint used.

## Gate status and limitations
SEC-001: candidate correction of the known legacy stdio entrypoint and local pilot session binding, real negative tool calls. Local trusted process authentication is not proof of remote end-user OAuth/device identity; original active transport and other legacy routes are not deployed or independently qualified. Same-UID malicious process/direct DB access outside the fixture boundary. A0/A3/A9 must bind the actual authenticated controller identity, isolate process and independently review every exposed route before live release.
SEC-003: local scoped backend exact request binding plus transactional checks, revocation before lease and worker-step/output gates passed. The shared unmodified WorkflowAPI's older callback still receives workflow_id, and standalone unprovisioned ledgers do not have pilot guards; A8 must unify these contracts and A9 must rerun original independent tests. Revocation between lease commit and process creation may still permit a process to start, but its guarded steps/receipts are denied. Expired queued grant fails closed with SQLite IntegrityError (queued row requires reconciliation). Independent emergency stop on revoked active grant remains A3/A9 work; ordinary cancel requires current grant. Active cancellation above used a valid grant, not revocation. No global security closure.
A2: baseline lacks gateway/jobs.py; A2 is reconciling pinned dependencies and authoritative run/session linkage separately. Native provider runtime not connected by this PR; no model call until verified A0/A9/A6 admission. A8 real fixture works independently. Docker is not required.
No CI/Android/remote/production acceptance, no registry expansion, no main merge. GO for isolated review, NO-GO operational release until integrated security and native provider gates pass.
