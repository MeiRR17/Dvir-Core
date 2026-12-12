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

## Collaboration cycle 2026-12-13

- Shared MCP v0.2 exposes project_status, shared_steps and assign_shared_step against the same local ledger as the native dashboard. Assignment is revision-checked scheduling metadata only; it is not an execution grant or agent authentication.
- Five focused tests passed, including synthetic Codex → Claude → ChatGPT assignment transfer, stale revision rejection, project mismatch rejection and preservation of draft/pending state. Regression: 86 run, 1 skipped, zero failures; ten smoke checks passed.
- Built, installed and restarted the native candidate and managed launchd gateway. Verified live MCP catalog, 35 project records, 30 visible steps and updated dashboard HTML. No model inference or actual three-model collaboration verified. Both billing attestations currently false; Claude CLI reports folder not trusted. Do not bypass those gates or infer model identity from assignment labels.
- Next: actual client handshake/trust and subscription admission, bounded joint execution and verified handoffs; roadmap discovery/import; model summaries with approved context.

## Explicit delegation cycle 2026-12-13

- Shared MCP v0.3 provides delegated_inbox, delegated_task, delegated_report. Local owner/controller dispatch stores an explicit goal, acceptance criteria, exact workspace checkout and discovered roadmap paths. Reports are revision-checked claims, not independent evidence. Existing plan ledger is still authoritative.
- Controller usage on the Mac: import delegated_work and call dispatch(project, agent, goal, acceptance). The named agent reads delegated_inbox filtered to its name, then delegated_task by exact ID, and records receipt/report/blocker through delegated_report with the latest revision. Native tool permissions, workspace trust and billing requirements remain in force; no automatic model invocation or file-content export.
- Seven focused tests passed, 81 regression tests run (one skipped, no failures), ten smoke checks passed. Native candidate installed; live dashboard and MCP showed the same real queued task for Claude. No inference was launched. The task requires native client commissioning before execution can be certified.
- Next: native provider admission and execution path, independent result verification, exact plan import mapping. Delegation records use a separate local inbox database and are not yet covered by the existing backup tool.

## Native development launcher 2026-12-13

- Added controller launch and dashboard button for delegated task IDs. Native interactive Claude Code uses acceptEdits; Codex uses workspace-write and on-request approval. The selected project's exact checkout is the working directory. Existing native trust/permission prompts remain intact, no unrestricted or root access, no automatic credential or billing changes.
- Admission is rechecked before opening Terminal and before invoking the native client. The owner sees the task goal and consents to native project processing. The prompt references the shared MCP task and result protocol. Launch request does not establish model execution or identity.
- Ten focused tests passed, 81 regression tests run (one skipped), ten smoke checks passed. Installed native v0.4 and restarted managed gateway. Installed launch attempt for task 3a745d41-d5ef-49aa-999f-a1c4ef8cddba blocked by BILLING_ATTESTATION_REQUIRED; no inference or terminal launch occurred. Live dashboard launch control verified. Native automatic/headless execution and actual agent result verification remain outstanding.
