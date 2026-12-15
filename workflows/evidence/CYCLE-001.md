# CYCLE-001 execution evidence

Date: 2026-12-15; authorized personal macOS fixture; Dagu 2.27.0, system Python 3.9.6.
Code commit: 0e95c4ecf125f33e494fab2c2cc337048a0940d0
Baseline: c1507142993c258d33cf128c9c29aafbdaf4e04c.
No raw private machine identifiers, provider balances, credentials, local paths or runtime DB in Git.

## Actual command outcomes

| Command / gate | Result |
|---|---|
| python3 -m unittest workflows.test_workflows -v | 24 passed, 0 skipped, exit 0, 19.895 s |
| RealDaguTests subset in above run | 6 passed, native installed Dagu |
| python3 -m unittest discover -s dashboard -p test_workflow_actions.py -v | 5 passed, exit 0, 0.007 s |
| A4 cross-branch qualification | passed with actual Dagu and actual A4 bridge; pinned source blob b6741b50513e7d3aef5c790da70acc01039879bb |
| git diff --cached --check | exit 0 |

A4 bridge test was run on the immediately preceding candidate before the pure
graph projection addition; it used A4 commit 88a2edcbd6479066ef93c3639f496c2c7365b5ac.
It observed canonical UUID, duplicate request identity, real successful run,
paged event replay, 6 artifact receipts, cross-principal denial, queued cancel,
0 network/provider calls.

Native-Dagu real tests: transient failure/retry + review/fix + verified
artifact; two queued runs drained FIFO; pause/resume preserves completed
node; cancellation requested then confirmed fixture termination; deadline
expiry during retry stops without final receipt; dispatcher process SIGKILL
during retry and fresh dispatcher reopens SQLite and reconciles without a
second delivery. Final success requires all six checksummed receipts and a
valid final artifact. Negative test with a process that exits zero without
producing evidence correctly fails.
Unit tests additionally cover missing/cyclic/duplicate/disconnected graph,
bounded attempts/budget, forbidden commands, duplicate submission from
concurrent callers, stale fencing token, unknown attempt exhaustion, scope
denials, event cursor, queue controls and React Flow projection.

Initial bring-up failed because Dagu did not pass PYTHONPATH. Changed to the
absolute entrypoint, then the real run passed. No initial failure is counted
as a successful test.

## Unqualified / skipped operational gates

No live agent inference or project execution: A2 billing admission false;
A6 authoritative resource reservation and A9 execution permit not integrated.
No real external side-effect reconciliation, human approval dispatch,
persistent deployed service, Android endpoint or network disconnect test.
The SIGKILL fixture proves local ledger recovery, not host power-loss,
network-partition or external-effect exactly-once guarantees.
No new spend, install, agent launch, ingress or deployment. A0 owns integration
and independent A9 review. A8-02/03/07 remain partial; V0.3 not accepted.
