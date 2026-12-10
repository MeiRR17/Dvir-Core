<!-- Codex task 9f50b094-098f-4f60-a1d9-7d7653c6667b; configured gpt-6.2-astra, high; native turn context only, independent backend model identity unverified; exit 0. Planning only, not approved execution. -->

# Module A — Architecture and control-plane contract

**Decision.** Use one local transactional ledger for project identity, approved plans, work claims, receipts and evidence. ChatGPT controls execution during an authorized project turn. The native macOS app reads the ledger and submits owner intents. Closing a chat preserves the work record. Further execution requires another controller turn or a separately commissioned executor with a valid grant.

The existing component descriptions are controller-supplied. This consultation used no tools, files or network access. All contracts and tests below are proposed. No source, build or live integration was verified.

## Identity and authority

| Record | Contract |
|---|---|
| Project | Mint an immutable `project_id` UUID locally, including for an idea with no repository. Double-click rename changes the display name and records its history. External renames require separate authorization. |
| Binding | Bind a project to a typed, scoped identifier. Examples are GitHub host plus repository ID, an explicitly confirmed ChatGPT project or conversation reference, and device plus registered checkout ID. Store paths, titles and remote URLs as observations. Multiple conversations and worktrees may belong to one project. |
| Plan | Give each plan a `plan_id`. Each immutable revision has a revision number and content digest covering objectives, dependencies, acceptance criteria and permitted targets. Record review, approval and execution grants separately. A revision change requires an explicit disposition for open work. |
| Task | Assign a durable `task_id` to one independently acceptable outcome. Carry it across revisions when the outcome is unchanged. Changed acceptance criteria invalidate prior eligibility until reviewed. Link replacement tasks to their predecessors. Reject dependency cycles. |
| Run and effect | Allocate a `run_id` at claim time. Carry project, plan revision, task and run on every execution receipt. A retry after a terminal failure gets a linked new run. An external effect retains its own stable operation key across runs for the same approved intent and target. |

An exact confirmed binding resolves a project. Discovery can propose candidates from names, paths or Git remotes. Conflicting claims on an authoritative binding suspend routing and preserve both records for review. A copied checkout must establish its own registration. **Continue never falls back to the frontmost window, most recent project or matching chat title.**

## Continue, transactions and recovery

1. Resolve the originating conversation, project and approved revision. Read outstanding effects, blockers, pause state and receipts. Reconcile interrupted work first. If context or authority is missing, return the specific missing binding or grant.
2. In one SQLite write transaction, deduplicate the controller request, check the current revision, dependencies, grant, device capacity, quota freshness and independent billing admission. Select the next eligible task by plan order with a stable ID tie-breaker. Create the claim, lease generation, run event and dispatch intent together. Use a unique active claim per task and serialize writes to a shared checkout or branch. Default to one active task per project until parallel capacity and independence are verified.
3. Dispatch through an allowlisted local MCP action. Persist intent before any effect and its receipt afterward. The broker checks grant scope, expiry and lease generation at the action boundary. Reuse a stable controller request ID on transport retries where supported. Concurrent turns observing an active claim report that run. If a connector cannot distinguish redelivery from a fresh owner turn, require a durable continuation token before advancing again.
4. A run moves from **requested → queued → running** only on executor acknowledgement with a fresh, attributable heartbeat. Show **blocked**, **review required**, **failed**, **cancelled** or **completed with evidence** as warranted. A stale heartbeat moves the run to reconciliation with its last-seen time. Lease expiry alone cannot authorize redispatch. Pause stops new claims. Cancellation is recorded as requested until acknowledged or reconciled.
5. After a crash, inspect the target through an authorized read. For example, reconcile a push against its intended commit SHA and branch, and a PR against its recorded repository, head and base. Record an observed success, retry a proven absent and safely repeatable effect, or block an ambiguous result. Never promise exactly-once delivery across SQLite and a remote service. Persist the task disposition and evidence before reporting completion or selecting more work.

## Adapter decisions

| Component | Boundary and fallback |
|---|---|
| ChatGPT and local MCP | ChatGPT selects eligible work. The local broker owns ledger mutations, scoped dispatch and receipt validation. The app’s Continue action can hand off to the bound conversation for an owner turn. Only a commissioned connection may acknowledge autonomous dispatch. |
| Codex/Astra, Claude Code and Foundry | Use the existing subscription gateway for bounded planning and independent review. Preserve each response against its input digest and review it before assembly. No automatic provider substitution or paid fallback. Treat Foundry as a candidate plan importer until its schema and revision semantics are inspected. Imported work starts as draft. |
| AutoPilot and ChatGPT projects | Use explicit opt-in, authorized extension origin and native messaging. Handoff moves from requested to awaiting confirmation to bound, or expires. Verify the final destination after redirects. If supported creation or identity readback is unavailable, have the owner create or select the project once and confirm the conversation binding. Leave uncertain routing blocked. |
| GitHub and results | Use an authorized repository adapter with separate local commit, development-branch push and PR permissions. A push requires a matching expected branch head. Results link the tested SHA, command, exit status, environment and artifact digest or verified preview receipt. Record observation time and distinguish documentation, inspected source, synthetic tests, compiled tests and live checks. |
| Native app and workspace | Use SwiftUI/AppKit for Overview, Projects, Plans, Agents/Runs, Activity/GitHub, Results, Devices/Resources and exceptions. Project views derive next work, receipts, quota age and blockers from the ledger. Show unavailable adapters as disconnected or unknown. New Project needs only an idea or name. Open Project restores context within the owner’s layout policy. |

Assign the control center to the first ordinary desktop on the configured management display where supported. Default the upper external to overview and previews and the lower to chats, editor and testing. Resolve roles from owner-confirmed screen UUIDs and current geometry, including negative coordinates. With one external or the built-in screen, retain reachable controls. Hotplug, wake or resolution change triggers observation only. One tiler owns layout; defer during interaction and preserve manual moves. Checkpoint before an authorized move. Offer recovery when Space identity is ambiguous. Keep labels in-app if safe Mission Control labeling or placement cannot be established on macOS 15.

## Security and migration

Use an OS-user-restricted local transport, typed actions and scoped device grants. Bind each grant to project, revision, allowed effects, repository, branch, device, limits and expiry. Confirm material external effects individually or through an explicit bounded grant covering them. Keep credentials in their existing authorized stores. Redact receipts and exclude private input from planner consultations. No public listener, security bypass, account changes, main merge or additional charges.

Start development on an isolated branch and checkout with a separate registry. Import existing catalog data in a transactional, versioned migration with a reversible ID map and snapshot. Run the app in observation mode alongside Hammerspoon. Transfer layout ownership only after explicit cutover. Rollback releases the native adapter lease, restores the previous authority and retains post-cutover receipts for reconciliation. Leave the concurrently edited AutoPilot checkout and live configuration untouched.

## Initial controller cycles

Each task is **proposed, unstarted**. Run in order. Each cycle produces a reviewable contract or patch and a labeled test receipt on the designated development branch.

| ID | Module and bounded outcome | Acceptance test |
|---|---|---|
| A01 | `Registry` schema, identifiers and migrations | Import a synthetic catalog twice. IDs and counts stay stable. Interrupt migration and recover the prior schema. |
| A02 | `Bindings` and discovery | Two same-title conversations and two worktrees resolve only by confirmed bindings. A conflicting repository claim blocks routing. Rename preserves history. |
| A03 | `Plans` and Foundry import boundary | Reject a cyclic plan. Import a fixture as draft. Editing approved criteria creates a revision and prevents reuse of the old grant. |
| A04 | `Broker` grants and gateway admission | Deny wrong branch, expired grant, stale required quota, paid fallback and disallowed device before dispatch. Audit records contain no fixture secret. |
| A05 | `Scheduler` and Continue | Race two requests for one project and replay a delivered request after completion. Observe one claim and one dispatch intent. A separate bound project remains independently routable. |
| A06 | `Runs` and effect reconciliation | Simulate a crash after a successful push before receipt persistence. Recover by SHA without pushing twice. A stale heartbeat or ambiguous target blocks redispatch. |
| A07 | `BrowserHandoff` and gateway adapter | Reject origin mismatch, redirect mismatch and stale catalog. A manual binding enables a subsequent owner turn. Disconnected adapters produce no running status. |
| A08 | `Results` and native projections | Reject completion with missing evidence or a mismatched tested SHA. Reopen the app after controller exit and recover the same receipts and next eligible task. |
| A09 | `DisplayRoles` and migration cutover | Exercise stacked, single-external and built-in configurations, negative coordinates, Space changes, hotplug, sleep, restart and denied permissions. Verify one tiler, preserved manual placement, no unsolicited switch and reversible cutover. Measure idle CPU before acceptance. |

**Open verification items.** Confirm macOS placement and labeling behavior, gateway heartbeat and quota semantics, connector request identity, supported ChatGPT references, Foundry format, GitHub permissions and installed display identities. A09 needs live hardware evidence before declaring display support. No owner decision blocks Module A. Branch targets, display roles and grants can be bound when their adapters are commissioned.
