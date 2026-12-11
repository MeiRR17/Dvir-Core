# Dvir Workflow — release acceptance and commissioning

## Verified baseline

The candidate baseline `e59a18d53297b22e660b23ef950e6ab43eadcdd4` was inspected in [CI run 158](https://github.com/MeiRR17/Dvir-Core/actions/runs/48695045391). Linux and synthetic Chromium integration completed successfully; macOS 14 was cancelled. These observations concern that exact commit only. They must not be attributed to subsequent commits.

## Release gates

| Gate | Required evidence |
| --- | --- |
| Exact reviewed commit | Full SHA and matching CI run, with no failed or missing required jobs |
| Linux regression | Successful required regression job |
| Chromium integration | Successful required synthetic browser job |
| macOS regression | Successful required macOS job; cancelled is not passed |
| Local Mac preflight | No blocking permission, environment or platform findings |
| Local commissioning | Owner-authorized managed instance, responsive HTTP, readable snapshot and ledger observations |
| Owner workflow acceptance | Owner-authorized representative project, linked evidence, local artifact verification, delivery ZIP and offline viewer |
| Recovery | Verified private cold backup and isolated recovery rehearsal; no automatic data replacement |
| Release selection | Reviewed commit staged, isolated smoke passed, code-only rollback understood |
| Release approval | Separate owner approval before any main merge or broader deployment |

## Local procedure

From the approved checkout, with a reviewed full commit SHA and explicit local authorization:

1. Inspect the checkout and the matching CI run. Do not pull, overwrite local modifications or change branches implicitly.
2. Run `python3 gateway/commissioning_preflight.py`. Resolve blocking findings.
3. Run `python3 gateway/commissioning_smoke.py`. This exercises a synthetic workflow under temporary HOME.
4. Run `python3 gateway/workflow_lifecycle.py start` and `python3 gateway/workflow_lifecycle.py health`. If an unmanaged instance occupies the port, stop and investigate; do not kill an unrelated process.
5. Open http://127.0.0.1:18766 locally and inspect the relevant workspaces.
6. Run `python3 gateway/commissioning_acceptance.py --include-smoke`. It emits bounded observations without project names, raw evidence, tokens, paths or credentials. The snapshot endpoint can initialize standard runtime directories. A missing ledger is not evidence of failure or of a passed acceptance gate; it remains unverified.
7. With explicit owner consent, execute a representative real workflow and inspect linked evidence, verified artifacts, the exported ZIP and the offline viewer. Keep all private material local.
8. Stop all writers and verify a private backup and isolated recovery using the documented backup procedure.
9. Record actual gate results, including the exact commit and date, before requesting release approval.

## Remaining blockers at baseline

The macOS CI job did not pass. The owner's Mac installation, owner-data acceptance, recovery rehearsal and release approval have not been demonstrated for this candidate. Current local-terminal access does not include Dvir-Core; do not bypass the connector's scope. Do not treat synthetic data, a local report, or CI success as authorization to merge or run agent tasks. The acceptance CLI deliberately never sets production-ready or merge-authorized flags.
