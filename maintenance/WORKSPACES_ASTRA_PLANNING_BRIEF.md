# Dvir Workspaces — Astra planning brief
Status: controller-prepared input, not Astra output. No execution authorization implied.

## Objective
Plan a native macOS local-first project control center, pinned to the first ordinary Space on the work display. One durable project entity binds ChatGPT project, GitHub repository, local checkouts, plans, agents, workspace and verified results. Owner supplies idea/name only; routine arrangement, checkpointing, recovery and project discovery should be automatic, reversible, and non-disruptive. Double-click to rename; Mission Control labels where safely possible. Preserve native Spaces and normal manual work.

## Existing code
- Dvir-Core feature/macos-maintenance: maintenance/dvir_project_spaces.lua, dvir_mission_labels.lua, dvir_workspace_profiles.lua, dvir_workspace_panel.lua, workspace_catalog_host.py, workspace_repository_inventory.py, test_project_spaces.lua. Existing per-Space tiler, safe overlays, automatic checkpoints, explicit recovery, repo inventory and graphical Hammerspoon webview. Not native standalone yet.
- ChatGPT-Tab-Autopilot feat/dvir-workspaces-integration: opt-in native catalog, project routing guard, local host contract. Live connection uncommissioned; active checkout has concurrent edits. Do not overwrite or reload it.
- Dvir-Core feature/agent-gateway-subscription-only: pinned official subscription-authenticated Codex and Claude, billing admission and bounded jobs. Use existing gateway; no additional paid services.
- Project Foundry: plan integration to be inspected, not assumed.

## Source audit
Investigate exact upstream revisions, SPDX licenses and transitive dependencies, maintenance, source structure, OS/architecture compatibility, API usage, permissions, resource footprint, testability, failure modes, integration surfaces, and attribution. For each classify adopt, adapt, CLI, inspiration, reject. Research leads only, not approved dependencies:
SpaceNamer, DeskJig, SpacePigeon, Spacewalker, Spaceman, Rename Spaces, Restore Spaces, SpaceKeeper, AeroSpace, EDN, Rooms, Open Contexts, AltTab, yabai, Hammerspoon, AgentMux, Paradev, Vibe Kanban, cmux, Wave Terminal, RepoRanger, Band Side Panel, Teebe, WorktreeManager, Milu, Trees, GitHub CLI, SnapTabs, Tab Session Manager, Circa, Bunch. Expand if useful; check actual repository identity and license. Do not invent verification. Prefer SwiftUI/AppKit, SQLite and supported interfaces unless evidence supports a better architecture.

## Constraints
Apple Silicon macOS 15 first, no required upgrade, free/local-first, no extra subscription/credits/API charges/developer membership, preserve key mapping and active workspace. No SIP disable, injection, private ChatGPT endpoints, browser security bypass, credential scraping, public listener, or account changes. Private macOS APIs require documented risk, version gates and safe fallback. Official browser extension/native messaging only with authorized origin and explicit opt-in. If no supported ChatGPT project-creation interface exists, specify bounded user-mediated fallback, not fictional automation. No publishing user data or merging main. No private identifiers or files in planning context. Distinguish documentation, inspected source, synthetic tests, compiled tests, and live verification.

## Requested Astra deliverable
1. Critique product requirements and existing design, enumerate assumptions and gaps.
2. Expanded candidate matrix with evidence to obtain, license gates and recommended adoption order.
3. Architecture decision records for native UI, workspace engine, registry, persistence, broker, GitHub, ChatGPT and AutoPilot, Foundry, MCP, agent lifecycle, results.
4. Canonical project identity, data model and migrations; exact matching, conflicting identity detection and duplicate handling.
5. Security and permissions: bounded actions, idempotency, confirmation for material external effects, secret hygiene, local-only transport, no bypass or quota evasion; audit trail and rollback.
6. UX and autonomous behavior: project-first overview, New Project, Open Project, agents/activity/results, double-click rename, ordinary desktop interaction, exceptions surfaced only when necessary.
7. State machines for discovery, provisioning, layout, recovery, browser handoff and reconciliation. Explicit partial failure, cancellation, crash/restart, retry and reconciliation strategies.
8. Detailed implementation backlog in dependency order: stable IDs, objective, specific files/modules, prerequisites, action, acceptance test, failure/rollback, evidence, and status per task. Group into milestones and small resumable controller cycles. No unsupported claims of live capabilities.
9. Test matrix including two displays, native Spaces identity changes, manual layout, duplicate titles, browser redirects, stale catalogs, concurrent branches, OS restart, permissions denied, CPU budget, and integration isolation.
10. Questions for owner: only genuine unresolved product decisions; separate blocking questions from safe defaults. Provide recommended default and tradeoffs. Do not ask again about known constraints.
11. Migration/rollback from Hammerspoon installation, parallel development without disruption, no main merge, explicit final acceptance checklist.
Return planning only, in English Markdown, with no execution, no network or filesystem changes. Controller will independently verify sources and commit an approved backlog after review.
