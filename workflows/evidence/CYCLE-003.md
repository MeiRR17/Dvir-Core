# A8 CYCLE-003 candidate

Exact base: 9ec7fd5fe6bf1f4d1723daeaf2a86dfd66a63529, PR #53. One P01 fixture, no new scheduler/templates/editor or native provider.
A4's guarded grant digest and WorkflowAPI now agree on integrated-fixture mode.
The existing SQLite triggers remain; the dispatcher additionally checks exact
current authority under the transaction immediately before Popen, at child
step admission and receipt commit. Expired queued work is terminalized before
leasing. Active revocation is observed by the owned Dagu supervisor; stop and
reconciliation are independent of normal execute authorization. Native inference
is not admitted. Guarded runs reserve through A6 SharedAdmission before launch
and retain the fixture lease until observed engine exit. Unknown effects retain
reservation. Cross-store admission is not atomic at this baseline; A6's C003
atomic port and A3's independently qualified process stop bridge must be
combined after their review. No claims of global SEC-003 closure or OS sandbox.

## Qualification

Mac terminal returned Session terminated; no current macOS execution evidence.
A branch-scoped public GitHub-hosted CI job is supplied with Dagu 2.27.0 Linux
release pinned by the release API SHA-256, exact checkout SHA, and mandatory
binary presence. Tests exercise actual A4 PilotBackend, guarded expiry,
revocation during provider simulation, and existing C002 recovery. Results
must be verified from the specific Actions run; no pass asserted here.
No public service, live Codex, payment, deployment or changes to main.
