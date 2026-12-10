# Workspaces handoff contract v1 — draft for implementation
This is the shared contract referenced by the two skills, not a claim of runtime support.

## Authority and versioning
GitHub contains immutable public-safe plan artifacts, exact task definitions, source references and permitted development records. A private local SQLite ledger owns project binding, active revision, grants, requests, leases, effect intents and receipts. Keep private repository IDs, conversation bindings, device IDs, credentials and sensitive evidence out of public repositories. No model output, manifest, plan approval, or skill authorizes an external effect by itself.

## DispatchManifest v1 (private)
Required fields: schema_version=1, project_id (UUID), repository_identity (host + immutable ID), target_branch, plan_ref, plan_sha256, graph_ref, graph_sha256, approval_ref, required_capabilities (set), created_at. References must resolve to exact immutable content. Grant references remain in ledger. A suggested next task is not authority. Recompute eligibility against active revision and dependencies in a single transaction. Activation requires expected-base compare-and-set.

## ScopeChange v1
Fields: project_id, base_plan_sha256, affected_task_ids, reason, evidence_refs. Foundry returns a draft successor and maps each old task to retained/modified/retired with new tasks identified separately. Review evidence applicability; active runs retain pinned revision or stop at effect boundary as explicitly decided. No blind reactivation or inheritance.

## Continue and effects
A request has a stable request_id, exact project binding and active revision. A claim issues run_id and monotonically increasing lease generation, with unique active task per project and checkout reservations. Store effect intent, operation key, target, grant and expected prior state before external writes. Reconcile ambiguous effects at the destination; a lease expiry never alone permits replay. A stale heartbeat is unknown, not running. Manual bootstrap work is bounded, serialized, and explicitly marked as not broker-claimed. Complete only with task evidence and all applicable H acceptance checks; unresolved effects prevent project completion.

## Planner admission
Astra High while native included usage is admitted; Opus High for unfinished planning only after confirmed Astra exhaustion and separate valid Claude subscription admission. Existing safety reserve at 95% is a hold, not evidence of exhaustion. No timeout-based fallback, paid usage, or private context without its separate authorization. Each module records input digest, route, requested model, observed model evidence, output reference and terminal disposition. Claude's non-inference quota endpoint is unavailable; retain existing provider hard-stop safeguards. ChatGPT validates plan and execution evidence.

## Commissioning
Verify manifest mismatch, stale revision, duplicate Continue, fencing, crash-after-effect, explicit pause, approved successor activation, quota routing and no-charge conditions. A successful fixture is not a commissioned live integration. Existing native layout and AutoPilot remain unchanged until qualified cutover.
