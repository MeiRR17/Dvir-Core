# Planner / Reviewer / Executor protocol

## Roles
ChatGPT High is the controller and default executor. Only escalate when ordinary reasoning is insufficient or the owner explicitly requests a stronger model. The pinned Chief Planner is Claude Opus 5.5; the independent reviewer is GPT-6.2 Astra. Roles may be swapped for a specific task, but use distinct reviewers and do not silently substitute models. Use the highest supported reasoning effort for genuinely difficult planning; use low effort only for commissioning tests. No paid API or usage-credit fallback. If quota/auth/model verification fails, stop the escalation and report it.

## Planning contract
Before planning, the controller defines goal, current state, allowed project and Git revision, allowed data, constraints, non-goals, security boundaries and definition of done. Read only approved artifacts. Send only approved public/synthetic text through the current external-model gateway; private project access is not enabled.

Planner returns one JSON object (no prose or Markdown fences):
- goal: concise measurable objective.
- steps: ordered dependency DAG (up to 100 steps; unique IDs).
- each step: id, action, dependencies, acceptance_tests, expected_files (relative paths), rollback.
- action: precise implementation method, affected symbols/interfaces, preconditions, concrete commands or test procedures where appropriate, expected result and failure handling. Commands are proposals, never instructions executed automatically.
- acceptance_tests: one or more individually falsifiable checks, including negative cases where appropriate.
- rollback: safe way to revert only that step; never destructive blanket reset.
- Split complex work until a step is independently testable and its output can be reviewed. Do not use arbitrary step counts as a quality metric.

## Workflow
1. Controller collects requirements and baseline; planner produces a candidate.
2. plan_create validates shape, relative paths, topological dependencies and stores the immutable candidate hash locally.
3. Independent reviewer checks correctness, completeness, edge cases, compatibility, security, budgets, tests and integration. If changes_required, produce a new candidate; do not mutate the original.
4. Controller records review via plan_review, then records authorization for that exact hash via plan_approve. These tools record trusted controller statements, not cryptographically authenticated reviewer identities or human approvals. They do not grant permission for publishing, payments, destructive operations or main merges.
5. plan_next gives eligible steps, plan_claim reserves one. Controller executes via already authorized tools in the appropriate project or isolated worktree, not by evaluating model-generated commands.
6. Run each required acceptance test, record real observed evidence using plan_finish_step. Missing evidence or unmet dependencies block completion. On failure, stop issuing new steps, report actual failure, and replan if necessary. Evidence validation checks completeness, not whether an assertion is true; controller must verify actual test outputs.
7. Final controller review of diffs, tests, requirements and residual risks. Commit only authorized artifacts to an appropriate feature branch. No main merge without explicit approval. Never push private plan state.

## Commissioning record — 2026-12-09
- Owner's fresh official Claude Usage screenshot showed session 0% used, weekly 25% used, credits $0, usage credits off, auto-reload off. This was manual, time-limited evidence, not automatic telemetry.
- A single isolated explicit claude-opus-5-5 commissioning turn was attempted through official native CLI with no tools, and rejected before successful inference: provider required Claude Code 2.1.280+; installed version 2.1.228. No fallback. Official update started toward 2.1.341; completion must be verified.
- Combined local MCP advertised 27 tools, including seven plan tools. A synthetic two-step plan passed a real local execution test: pre-review and pre-approval claims rejected, self-review rejected, dependency ordering enforced, missing evidence rejected, Python sorting assertions passed, final ledger completed.
- No actual Opus 5.5 plan or independent Astra review has yet been verified in this workflow. Native Claude quota automation and first-class ChatGPT connector discovery remain open. No arbitrary execution is implemented in the plan ledger.

## Live planner/reviewer/executor commissioning — 2026-12-09

A complete synthetic planning cycle was executed through the Mac-local MCP bridge after the Claude admission fix. Opus 5.5 returned its exact model identity and three-step plan; native quota events reported allowed, isUsingOverage=false and overageStatus=rejected. Codex was configured for GPT-6.2 Astra (OpenAI provider, no reroute event observed; backend model identity not independently attested). Its first review required corrections: iterator consumption, result-object independence and explicit assertions. The ledger recorded changes_required. The original Opus session was resumed with the critique, produced a revised plan, and a second Codex review accepted it. ChatGPT controller recorded authorization limited to the synthetic local exercise and independently implemented the function in memory, claimed steps in dependency order and recorded actual assertion results: S1 3/3, S2 8/8, S3 4/4. Final ledger state completed. No private project input, project file changes, paid API, credits purchase or main merge. This proves the synthetic handoff, review, revision, resume and execution path, not production-scale project execution. The original user-requested real-project acceptance test and direct ChatGPT connector discovery remain open.
