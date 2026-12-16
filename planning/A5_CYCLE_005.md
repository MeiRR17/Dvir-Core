# A5 CYCLE-005 — Local Protected Preview Delivery

Baseline a46cf361908f0115e31fdc436d7b9a06fcb84225, integration/cycle-004-qualification.
No deployment, LaunchAgent replacement, tunnel or external ingress. This is a
candidate for local synthetic preview lifecycle only. Separate gates:

* Preview lifecycle: exact clean SHA, fresh builds in disposable local Git
  clones of baseline and candidate, actual product HTTP readiness, denied
  unauthenticated/legacy routes, crash before and after health and at pointer
  write, first-install failure, idempotent recovery, active lifetime lock,
  cross-SHA rollback, invalid SHA and tampered/extra member denial.
* Preview commissioning: additionally A1 actual browser, A4 same-run HTTP/MCP,
  A8 guarded Dagu, A9 independent exact-integrated-pin verification and actual
  OS/process containment. This test never runs a dispatcher or AI. Private
  HOME/env and staged manifest are not a security sandbox. Do not commission
  before A0/A9 approval.
* Production: original A9 Production Health Gap test remains unchanged and
  runs in its own job, **failure is failure**. Legacy apply intentionally
  blocked; no production release approval from a green preview job.
* Native and Android gates remain separate, no live inference or remote access.

## Personal Mac command (A0 authorized execution)
From a clean reviewed exact checkout, use existing Python 3.11+ and Node 22+:
```sh
python3 planning/a5_local_preview_delivery.py --source "$PWD" --commit "$(git rev-parse HEAD)"
```
Must have baseline commit a46cf361908f0115e31fdc436d7b9a06fcb84225 locally. Builds require npm dependencies
from lockfile (no install scripts, no global package install). Temporary
directories and owned child are cleaned up. No active services touched.
JSON is sanitized (no session keys, personal paths, port, catalog or host
identifier); share JSON and exit code with A0/A9. Hosted macOS CI is not
personal Mac evidence. Same exact merged commit must be retested. No trusted
attestation is inferred from JSON alone. This does not install a persistent
preview or prove whole process sandboxing.

A1/A4/A9: use selected generation and the private session ready.json handoff
for browser/HTTP tests; A8 owns bounded execution. Do not switch source trees,
reuse stale dist, or expose the local port. A0 owns actual commissioning.

## Darwin readiness follow-up
The previous macOS job failed with no unique live readiness. Its child output
was discarded in finally; the original failure could not distinguish exit,
backpressure, missing/stale marker or a slow stage. The supervisor now uses
an exact per-launch identity and process-bound private marker; file-backed
stdout/stderr has no pipe capacity deadlock, and bounded sanitized phase
and exit diagnostics distinguish failures. Startup deadline stays 30s.
Existing HTTP health, asset hashes, manifest and rollback checks are unchanged.
Regression tests cover output larger than a pipe, stale handoffs, early exit
and wrong process identity. No production or service changes.

Darwin follow-up 2: run 49874508760 isolated the real startup stall after
fixture-provisioned (0.116s), before loopback-listening, with child alive.
The stdlib HTTPServer.server_bind calls socket.getfqdn even for numeric
loopback; explicit shared mode now binds through TCPServer.server_bind
and records the numeric server name/actual port, bypassing reverse DNS.
Legacy nonshared listener remains unchanged. A regression makes getfqdn
raise, proves the old stdlib path calls it, and verifies that the real
shared create_server still binds and accepts a TCP connection. A bounded
faulthandler stack diagnostic is enabled during live startup for any
remaining stall; no deadline increase. The previous diagnostic identifies
create_server, but did not capture the old resolver stack.
