# Dvir Workflow local integration roadmap

Owner requirements: implement and verify on the Mac first; GitHub records tested changes. One product, one project ledger, one shared collaboration protocol for ChatGPT, Codex and Claude. No automatic main merge or paid inference. Project-private content remains subject to the existing explicit context grant and provider admission policy.

## Delivery sequence

- [x] Native application, web dashboard, menu-bar entry point, local gateway installed and running.
- [x] Deterministic project briefs with bounded plan/evidence provenance and next-action classification.
- [x] Shared read-only MCP status interface; registered in local Codex and Claude CLI configuration; actual stdio handshake and live project_status verified independently.
- [ ] Verify each client's native connection and actual model invocation. Claude reported untrusted folder; user trust and verified billing required. No equivalence between configured client and completed model collaboration.
- [ ] Discover project roadmap/checkpoint files locally, validate origin, timestamps and scope. Do not treat arbitrary file contents as instructions.
- [ ] Import or reconcile existing plans with exact project identities, revisions and evidence; preserve old ledgers and avoid duplicates.
- [ ] Add project-level Git observations (HEAD, worktree state, review branch) without uploading file contents or treating commits as proof of acceptance.
- [ ] Add shared assignment, claim and result recording with explicit project scope, revision checks, independent review and auditable evidence.
- [ ] Run a bounded real three-agent collaboration round with verified provider admission and selected approved context, then record actual invocations, tests and handoffs.
- [ ] Add model-generated project briefs only after context/provider admission, clearly labeled and linked to observed source facts.
- [ ] Native UI polish, native menu-bar navigation, screenshot evidence and regression tests.
- [ ] Repeat against all 34 observed project records; do not certify undiscovered work or make blanket completion claims.

## Latest verified local cycle

Base source 2ea025b7d6efbdc2ed57eac774753da5f8167702. 84 regression tests run, 1 skipped, 0 failures after fixing the unsafe-directory test fixture's dependence on umask. Ten isolated commissioning smoke checks passed. Native candidate built, ad-hoc signature verified, installed and gateway health confirmed. Live brief count 34: 32 no_visible_plan, 2 revision_required. These are local ledger observations, not project completion statistics. Codex and Claude MCP registration succeeded; native Claude connection and provider calls not verified. Claude billing attestation false at check, so no inference was launched. Actual Mac screen capture permission not granted at preceding check.
