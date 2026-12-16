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

## First candidate actual result

Commit 18bcaeb3528ca015f222a473d42cda152655b1f9, GitHub Actions run
49718139417, job 153154814443: pinned Dagu release checksum verified;
33/33 workflow tests and 11/11 PilotBackend tests passed, no skips.
The tests include actual guarded Dagu success, expired queue without Popen,
and revocation during acknowledged synthetic task, with resource release.

## C003 peer ports

When the exact A6 C003 port (PR #60, commit 1c310ea31ea1c37cc4567969a6bf327aef5a2d24,
blob ce67ceb56b0bcc6cc9ba1115d613fbd35f057aec) is present, reserve and bind before Popen inside the
canonical write transaction, assert at Popen/step/receipt, settle in the same
transaction as terminal run state. No second lease. Without the port only
the prior baseline fixture SharedAdmission path is qualified. A3 PR #55,
commit 73ae0de72e969935f21ecc0dbc0d288f45850232, blob 71da467cddea4dcc9f7ec49a19098426a308fd4a,
is used for exact known synthetic turn stop, with independent local stop
authority and synthetic-only quiescence (no provider process). This does not
qualify native process-tree termination.

New-fence canonical crash transfer remains deliberately blocked until A3/A6
prove old Dagu engine quiescence. The previous baseline recovery path retains
same-task replay for synthetic runs. Canonical unknown holds lease and forbids
redispatch; no claim of full recovery or SEC-003 global closure. The new CI
step qualifies both exact peer files as a temporary overlay, not a merge.

## Second candidate actual result

Commit 63e4c48371c1e6112755e441c28cbfb77104e296, Actions run
49718479595, job 153155983292: 34/34 workflow tests + 11/11 PilotBackend
tests passed; 4/4 repeated authoritative cases with exact A3 and initial A6
C003 peer files passed. No skips. The canonical crash case intentionally
retains the same reservation, marks outcome_unknown, and does not resubmit.

## Latest peer composition qualification

Next CI overlays A6 final commit 8f58bb47a11bbc11bbddc6a2500d6666ecd49448 and A4 product commit cf290e73dc55a29bf7adbde12b20e0cf9b747ee9
on this isolated runner, verifying exact Git blob hashes before running
A4's actual loopback product Handler and MCP stdio same-run qualification.
A3 remains pinned to 73ae0de72e969935f21ecc0dbc0d288f45850232.
One harness-only adaptation: A4's expected_contract condition used hasattr(resource_admission, CanonicalAdmission); the actual A6 class is in resource_final_admission.py. Detect that file instead, preserving the required a6-canonical-v1 assertion and all actual product code.
New negative cases expire grant after admission but before Popen, and revoke
between step computation and receipt. They must pass before final claim.
No real Codex, no account assertion or owner-device acceptance.
