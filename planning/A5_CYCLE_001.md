# A5 CYCLE-001 — isolated qualification candidate

Base: c1507142993c258d33cf128c9c29aafbdaf4e04c. A0 architecture: bb4294a5ce88521bc92a573196a0d9a920fca15c.
This branch adds an opt-in/reusable GitHub-hosted CI qualification fixture for
the existing dashboard. No production apply, launchctl, provider invocation,
remote ingress, service installation, database migration or shared API change.
The SQLite schema is a synthetic test, not canonical state. Existing release.py
and deployment scripts remain byte-identical.

Run in a clean authorized checkout with existing Node 22 and Python 3.11+:
```sh
python3 -m unittest discover -s planning -p test_release.py -v
python3 planning/validate.py
(cd dashboard-refine && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
python3 planning/a5_release_fixture.py --output /tmp/a5-fixture-evidence.json
```
Run on GitHub-hosted public standard runner, no secrets or deployment credentials.
The workflow is reusable for repositories with this exact layout; portfolio-wide
contract, protected production promotion, and a real preview URL are not implemented.
Static preview is loopback-only and does not demonstrate API/PWA/mobile behavior.
Timings describe a temporary filesystem transaction, not a live deployment.
SQLite uses an independent temporary database with WAL, deliberate process exit,
integrity check and SQLite backup/restore; no existing state is read or modified.

Remaining gates: authorized Dvir-Core terminal, local checkout vs remote comparison,
live ports/versions and Colima/Compose qualification, durable shared state owner
contract, actual gateway/agent/Dagu execution, A1 real mobile PWA update, A3
approved authenticated transport, exact real deployment and recovery timings,
independent review and A0 integration. Do not mark these accepted based on CI.
Rollback for this change: do not merge the PR, or revert its commit in a reviewed
branch; the existing deployment/rollback script and private runtime are untouched.
