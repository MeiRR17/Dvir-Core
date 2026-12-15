# A4 CYCLE-002 — scoped RuntimeBridge pilot

Baseline e9a35dcac650e945e7e45072269c867bd7808bb3; PR #42; A0 coordination #18 comment 7750331125.

This patch explicitly binds the existing scoped stdio entrypoint to the real A8 WorkflowAPI/Ledger in a disposable synthetic fixture only. The existing catalog remains unchanged. No remote listener or direct provider/terminal tool is available in pilot mode. Existing default scoped catalog is unchanged. API v1.0 snapshot is unchanged.

SEC-001/003 candidate remediation: server-side local launch credential (random token, SHA-256 binding in private SQLite grant table), fixed fixture identity/project, workflow version/definition digest, canonical input digest and exact idempotency key, expiry and revocation. No model-supplied principal, project, token or grant creation. A8's actual writes are guarded within the same SQLite transaction; reads are guarded under SQLite writer reservation while A8 obtains its snapshot. No new run store/scheduler. A8's native idempotency/ownership, event replay and cancellation semantics retained. This is local process authentication, not proof of account-level OAuth or an OS isolation boundary. Same-UID trusted launcher/DB access remains out of scope. Existing direct worker and legacy runtime paths are not promoted; A8/A9 must enforce grants at worker dispatch and every effect, and A3 owns independent emergency stop (regular grant revocation denies regular cancel). No external or paid action allowed. No claim SEC-001/003 closed globally.

A2 provider runtime remains blocked: baseline lacks gateway/jobs.py, adapter has no qualified authenticated project dispatch or fresh account-side billing proof. No model call; actual A8 synthetic path is the first pilot. A2/A8/A9 coordination requested. No Docker dependency.

Tests: test_pilot_backend.py (real ledger; no mock scheduler), qualification_pilot_mcp.py (existing FastMCP stdio handshake, actual Dagu fixture, read/submit/cancel and negative tool calls). Exact observed results will be recorded after running; no current pass claim.
