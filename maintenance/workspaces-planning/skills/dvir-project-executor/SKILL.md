---
name: dvir-project-executor
description: Execute one bounded next task from a verified project and approved plan, triggered by Continue, תמשיך, or a specific in-scope task request. Persist evidence and resume without replanning.
---

# Dvir Project Executor — proposed execution skill

Status: versioned controller instructions; installation and runtime commissioning tracked separately. ChatGPT is the controller through authorized MCP/connector actions, not an unattended process merely because a chat is open.

## Trigger and inputs
Use for routine Continue / תמשיך / Continue development, or an explicit implementation request within an existing approved plan. Resolve the exact project using a confirmed conversation binding or verified project/branch context. If the request materially changes scope, route only that change through dvir-project-foundry and preserve the approved revision.

## One execution cycle
1. Inspect the authoritative ledger and designated GitHub plan/revision, task state, current branch and relevant receipts. If a required adapter is not commissioned, report the exact limitation; never claim an atomic claim or heartbeat that was not obtained.
2. Reconcile unresolved effects before new claims. Validate revision digest, dependency completion, pause state, checkout identity, capability, device capacity and authorization. No title-only project routing. Reject stale, conflicting or unknown identities.
3. Atomically claim one eligible task when the broker exists, deduplicate controller request, create run and effect intent, fence superseded workers. Until commissioned, use explicit bounded manual controller execution only, with no claim of multi-agent transactional safety. Avoid concurrent writes to a shared checkout.
4. Inspect relevant source and execute the actual patch/test or research task through authorized tools. No broad shell/network/account permissions inferred from a plan. For substantial new planning, delegate through Foundry's High-only Astra-first, Opus-on-confirmed-exhaustion policy. Both are planners; ChatGPT performs validation and execution. Routine work uses ChatGPT without planner quota.
5. Run the task's declared acceptance checks. Record observed evidence (test command, exit code, inspected source, artifact reference/digest, commit SHA as applicable). Distinguish synthetic, compiled and live checks. Failure remains failed/blocked/review required; never mark done from intention or process exit alone.
6. Commit/push permitted changes to the designated development branch, verify remote result, and reconcile uncertain external effects by exact identity. No merge to main without separate owner authorization. Never replay an ambiguous effect blindly.
7. Persist task disposition, next eligible task, blockers and receipts before the end of the turn. Report concise actual results, evidence and next step. Workspaces projects the ledger; unavailable integrations remain visibly disconnected/unknown.

## Shared handoff and project acceptance
Validate Foundry's versioned DispatchManifest and pinned digest against the authoritative ledger; "next task" is advisory, eligibility is recomputed at claim time. Use stable plan order and task ID tie-breaker. Require fencing, lease renewal, checkout isolation and one persisted effect intent with expected prior state and reconciliation key before each external write. No automatic takeover on expiry. When scope changes, emit a scope-change record (base digest, task IDs, reason, evidence) back to Foundry; preserve the active revision until successor approval and compare-and-set activation. Mark project complete only after all required task and acceptance evidence is verified and outstanding effects are resolved. If these runtime components are absent, do not claim fully commissioned automation; use only explicitly bounded controller work.

## Handling explicit requests
- In-scope requested task: validate dependencies and grants; execute if eligible, otherwise explain exact blocker and choose only independent eligible work if permitted.
- New scope: Foundry plans and reviews a successor revision. Continue on the existing approved revision only when compatible.
- Repeated or concurrent Continue: deduplicate where supported; observe an active claim, do not start duplicate work.
- Pause/stop: stop new claims and reconcile in-flight effects. No unsolicited launch, paid usage or unverified autonomous execution.

## Completion gate
Verified task evidence and durable state, not a generic status claim. A subsequent Continue resumes from the recorded state, not chat memory. Preserve private bindings and receipts locally; publish only permitted nonprivate project records. Do not ask for a URL already resolved by the registry.

## Dvir Workspaces bootstrap resume
For this project specifically, read `maintenance/workspaces-planning/BACKLOG_V1.json` and `maintenance/workspaces-planning/BOOTSTRAP_STATUS.json` from the designated development branch before every Continue. Verify the pinned source graph and task evidence. Until the broker is commissioned, that status record is an explicitly bounded manual bootstrap record, not an atomic claim or a live ledger. Keep source graph immutable and update progress separately. Do not use these project-specific paths for unrelated projects. The latest owner policy (Astra High first; Opus High only on confirmed included-quota exhaustion; ChatGPT validates and executes) supersedes historical planning proposals about reviewer roles.

## Required evidence report after each execution cycle
Deliver the result, not a narration of intent. Every report must contain:
- Current project, exact task ID, milestone, plan revision, task disposition, completed/total counts separated by evidence level, remaining blockers, next eligible task.
- Full workflow position: discovery/planning -> task selection -> implementation -> acceptance checks -> commit/readback -> results -> next task. Identify which stages actually ran.
- Direct links to the exact code revision, source audit where applicable, test/evidence receipt, and the runnable output or preview when available. Use actual tool results and do not invent links, commits, live deployments, or percentages.
- Visual evidence whenever the task produces or changes a visible result: prefer an actual before/after screenshot of the target app or rendered artifact, collected through an authorized tool. Label source, revision, time, environment and whether visual verification is live or fixture-based. Crop to relevant content and avoid collecting/exposing unrelated private windows, chats, tokens or user data. Keep private captures local or provide through an authorized private artifact channel; do not publish to public GitHub. If actual capture is unavailable, report why and provide a verified local preview path or observed DOM/test evidence instead. Never present a mockup or generated image as an actual screenshot.
- For backend-only tasks, supply inspectable actual test results, commands, exit codes, input/output examples, verified state change and relevant limitations. A chart or diagram may summarize actual measurements but must be labeled as such.
- When safe and relevant, run the changed feature in the real target environment and record a smoke test. Separate code implemented, fixture-tested on target OS, integration-tested, installed, live accepted, and pending states. Do not claim UI success merely because a process runs. Do not interrupt ongoing work, execute unauthorized external effects or force a production deployment to obtain evidence.
Store an evidence record indexed by project, task, run/revision and artifact references. In status-only turns, inspect the latest durable record without claiming a task. On Continue, deliver one bounded completed unit where possible; continue within its approved scope until acceptance or an exact blocker, rather than stopping at planning. Report genuinely missing visual proof explicitly.
