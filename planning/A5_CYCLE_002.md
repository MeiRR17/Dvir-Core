# A5 CYCLE-002 — exact source qualification

Source pin e9a35dcac650e945e7e45072269c867bd7808bb3 (PR #42). Qualification harness is separate from the exact
source checkout, no candidate source modifications. GitHub-hosted Linux fixtures
only; no live providers, secrets, personal runners or remote ingress. Existing
release.py and SQLite fixture are reused. Test matrix records failures and skips
per component; A7 research remains separate, macOS-only and actual Dagu checks
are not proven by Linux. No aggregate pass claim for independent fixture tests.

Preview artifact contains only fixed-manifest compiled UI files and synthetic
screenshots/evidence. It deliberately contains no backend or data. Browser
fixture binds loopback, intercepts API calls and tests blocked live submission.
Do not expose it to the phone via unauthenticated port or public hosting.
For actual phone acceptance A0/A3 must provide approved authenticated HTTPS
with deny-by-default access, exact artifact digest, isolated synthetic backend
and no personal-state routing; verify unauthorized access denied, Android
installation, version/reconnect and rollback. No production deployment.

Native Gateway composition is blocked: gateway/jobs.py absent on pin, runtime
and budget_policy differ from approved Gateway. A2 owns precise dependency
closure and A0 owns shared binding; do not merge entire divergent branches.
Shared source blobs match approved feature/agent-gateway-subscription-only
b51c110d901d3f6536424199fd2d4fc778e4795b as observed via GitHub tree inspection.
The host MCP does not advertise Dvir-Core; local service status, real runtime,
and Android tests are NOT_RUN. A9 gates remain mandatory. Rollback of this PR:
decline or revert additive test-only changes; no existing runtime modified.
