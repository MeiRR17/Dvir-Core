---
name: dvir-project-foundry
description: Bootstrap a new project or plan a major new scope, from owner intent to a reviewed, versioned and executable backlog. Reuse existing projects, bindings and the existing Foundry implementation where verified. Never invoke for routine Continue.
---

# Dvir Project Foundry — proposed planning skill

Status: versioned controller instructions; installation and runtime commissioning tracked separately. Not a new execution authority. Inspect the existing Project Foundry before replacing or extending it. The owner normally provides an idea, project name or requested outcome, not URLs.

## Trigger and inputs
Use when the owner requests a new project, material change of scope, a new capability that the active plan does not cover, or an explicit planning/research pass. Resolve exact project identity first; do not create duplicates. Inputs: goal, existing confirmed project ID if any, permitted source context, constraints, current revision and available capabilities.

## Pipeline
1. Read verified registry, repository/checkout binding, existing plans and receipts; reconcile duplicate identities. Preserve owner decisions. Ask only when ambiguity would cause work on a different project or a consequential unresolved choice.
2. Discover reusable public source candidates; verify identity, pinned revision, license, dependencies, integration surface and compatibility. Record evidence class; do not present speculative adoption as tested.
3. Define product requirements and acceptance checks. Route substantial planning to subscription-authenticated Astra (`gpt-6.2-astra`) at High only. When its included quota is explicitly exhausted (not a timeout, unknown quota, authentication failure or billing denial), continue remaining planning with Claude Opus (`claude-opus-5-5`) at High only under the owner's authorized policy and existing gateway admission. Both are planners; ChatGPT validates the plan and evidence. Preserve completed modules and exact input provenance; never silently switch mid-turn or retry ambiguous work. Claude quota is currently not directly observable; permit only the existing subscription/no-overage admission safeguards, stop on provider refusal. No paid fallback, private content without applicable permission, other model substitution or unverified model claims. Record requested model, status, input digest and result reference.
4. Consolidate the plan into atomic stable tasks. Each task has goal, scope, dependencies by exact task ID, intended files/components, acceptance checks, failure/rollback, required capability, evidence class, and status. Normalize cross-module ranges into explicit dependencies; reject missing IDs, cycles and incompatible task contracts.
5. Review conflicts and assumptions; distinguish required owner decisions from safe defaults. Record approval of an immutable plan revision separately from grants for external effects.
6. Provision only the authorized resources, using idempotent operations with exact target verification. Reuse existing GitHub repo and ChatGPT project when confirmed. If supported ChatGPT creation/binding is unavailable, expose a bounded one-time owner handoff; do not bypass restrictions. Store private account IDs and device bindings locally, not in public repositories.
7. Save plan, decisions, dependency graph, source audit and status in the designated development branch and local ledger when available. Output exact project ID, approved revision digest (or draft status), next eligible task, blockers and handoff to dvir-project-executor.

## Shared handoff and revisions
Emit a versioned DispatchManifest: project UUID, exact repository ID, authorized branch, immutable plan reference and SHA-256, graph reference/digest, schema version, approval reference and required capabilities. Private grants and account bindings remain local. Stage the draft before provisioning; verify target and published digest before activating. Do not include a private manifest in a public repository. A scope-change request from Executor includes base digest, impacted task IDs, reason and evidence; map retained, modified, new and retired tasks explicitly. Activate the successor only against the expected base revision; do not silently carry forward invalid evidence. Decide whether active runs finish on the pinned revision or stop before further effects. See the shared handoff contract in the repository planning root.

## Completion gate
A plan is ready for dispatch only if the graph validates, target is confirmed, plan review and approval are recorded, and applicable action grants exist. A draft never grants authorization. Do not start development merely because planning returned text. Do not merge main or overwrite occupied worktrees. Report unavailable adapters and evidence honestly.

## Current Workspaces bootstrap
Use ../../ASTRA_MODULE_A.md and ../../ASTRA_MODULES_B_H.md (paths relative to the planning root, not literal shell commands) as source proposals. 80 task IDs A01–G11 plus H01–H07 acceptance checks. Consolidate exact dependencies and inspect existing Foundry before commissioning. Do not re-run planning needlessly.

## Evidence requirements in every plan
Specify an observable result, target environment, acceptance procedure, evidence artifact, and expected visual evidence for each user-facing task. Design end-to-end live verification separately from fixture tests; use direct versioned source references and do not require public disclosure of private screenshots or data. Executor reports the actual workflow position, test output, artifact links and remaining gates after each cycle. A planning diagram is not evidence of a working application.
