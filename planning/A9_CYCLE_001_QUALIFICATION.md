# A9 CYCLE-001 — isolated qualification increment

Baseline: bb4294a5ce88521bc92a573196a0d9a920fca15c; architecture ADR 10, issue #27. No live installation, remote endpoint, account access, merge, deployment, provider call or paid fallback.

## What this change does
Adds a controller-only RBAC/ABAC/capability preflight over the existing Workspaces SQLite broker. Fixture grant consumption and sanitized audit append share a transaction. The existing scheduler is not replaced or bypassed in production. L2 allows only four existing typed local actions; L3 is limited to explicitly qualified inspect/test. Material actions and provider consultation are not admitted by this slice. A public-source Git push is treated as external and requires an explicit owner envelope allowance; private-target egress is not qualified. A single trusted owner envelope can be referenced by multiple separately scoped broker grants; issuance remains controller-only. The envelope and observations are synthetic inputs in tests, not independently authenticated identities. No raw arguments, approval text or credentials in audit. Append-only triggers are not protection against a database administrator.

## Findings / remediation
| ID | Severity | Evidence at baseline | Required fix | Gate |
|---|---|---|---|---|
| A9-C001-01 | High | workspaces/broker.py and scheduler.py trust controller-supplied device enrollment and approval; gateway integrated_mcp.py on 413ac11 exposes original handlers | authenticated principal/worker binding and mandatory local enforcement on every effect; no bypass through legacy endpoints | NO-GO live |
| A9-C001-02 | High | workspaces/runs.py begin_push returns a permit, explicitly not a Git invocation; tool/OS execution isolation is not commissioned | independently test actual adapter, no-follow filesystem access, protected branch and worker fencing | NO-GO live |
| A9-C001-03 | High | gateway/context_grants.py on 413ac11 accepts controller approval text; tool schema validates shape, not identity | authenticated, exact owner consent and pinned tools; test real private-data egress | NO-GO external transfer |
| A9-C001-04 | High | planning/INTEGRATION_PROTOCOL.md documents non-crash-atomic release; release.py only restores fixed files | crash recovery and independent data restore, verify exact release and prior compatible artifact | NO-GO production |
| A9-C001-05 | High | A0 acceptance requires actual Android and Mac session; current connector exposes only Music/DvirStudio project scope | A0/A2/A3/A5 provide authorized fixture endpoint, actual mobile session evidence and exact commit | NOT_RUN |
| A9-C001-06 | High | resource observations are trusted assertions; fixture does not reserve resources across dispatch | atomic scheduler resource reservation, fresh provider quota, hard execution deadline and cancellation | NO-GO autonomous runtime |

## Acceptance
CI is scoped to this branch, GitHub-hosted runner, read-only repository token, no credentials persisted, no provider calls. Check actual run results separately. Unit fixtures are not mobile, OS isolation, live cancellation, actual quota, device identity, or production rollback proof. Evidence records show admission only, not an executed effect. A0 owns shared API, migration and deployment decisions. No claim that A1–A8 products pass.

Decision: GO to isolated review; NO-GO live L2/L3 qualification and V0.1 release until mandatory gates pass.

Initial CI run 49648516075 at 09a45ce845964f73aabe9cc2eb71ec0091687aee: 11 new tests passed; full Workspaces discovery failed to import the existing workspace_catalog_host because the CI PYTHONPATH omitted maintenance. The rollback and budget steps were skipped, not passed. The follow-up fixes the import path and makes independent checks run even if regression fails; it adds public-push egress and positive edit admission fixtures. No existing tests were weakened.
