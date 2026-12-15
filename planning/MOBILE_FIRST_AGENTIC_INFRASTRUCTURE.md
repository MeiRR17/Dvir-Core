# Mobile-first personal agentic infrastructure — delivery charter
Decision date: 2026-12-15. Status: owner-directed planning and discovery; no new runtime or release claims.
Integration baseline: feature/macos-maintenance. Coordinate through existing issues #18 (A0), #17 (agent gateway) and #30 (delivery). Preserve the existing planning/backlog.json and INTEGRATION_PROTOCOL.md; this is a sequencing overlay, not a competing implementation or a declaration that existing gates passed.

## Outcome
One owner-controlled mobile/web/desktop command center, able to submit a goal, select a project/workflow, monitor persistent jobs and artifacts, approve material actions, and resume work. Retain the existing Dvir Core control plane and Dvir OS product boundaries. Prefer one useful vertical slice over another broad backend-only cycle. No new paid services or hardware by default; use existing subscriptions through supported authentication and existing authorized personal devices. No Tailscale. Never interpret a chat subscription as API credit or unrestricted automated access.

## Architecture and ownership
- Dvir Core owns the project registry, workflow definitions, normalized job state, approvals, evidence, resource/entitlement inventory and adapter interfaces. Existing reviewed UI first; mobile responsive PWA with stable authenticated HTTPS when authorized; native app only if required.
- GitHub is source of code/versions, not a secret store, task execution database or raw private-data backup. Private operational inventory stays in an authorized private workspace, not in this public repository.
- Prefer official agent CLI/SDK/app-server and supported MCP transports; no browser-based account automation as critical execution path. ChatGPT and mobile UI are optional control clients over the same authorized control plane.
- Evaluate Happy and Paseo on identical tasks, not install both permanently. Prefer a permissively licensed upstream that provides mobile control, documented programmatic session operations, resumability, scoped permissions and self-hosted relay where supported. Verify exact repository, license, versions and plan entitlements before choosing. Do not claim either is already integrated.
- Maintain independent source copies where licensing permits. Preserve upstream history, remotes, copyright/license notices and reproducible version pins. Keep custom UX/workflow/policy in Dvir-owned extensions/adapters; maintain a small documented patch queue only when required. Public forks must never contain private configuration or data.
- Upstream sync: detect release -> review changes/licenses/security -> isolated upgrade branch -> replay patches -> contract/unit/end-to-end tests -> owner review -> staged rollout -> rollback. No unattended production promotion. Automate discovery and test preparation, not unreviewed installation.
- Evaluate Activepieces/n8n for general workflows; select one only after a successful local slice. Prefect/Snakemake candidates for scientific workflows; add only when needed. Stitch via official supported interface after MVP; keep design contract/assets/versioned references in repository. Treat generated code as untrusted until reviewed.
- Adopt least privilege, per-project worker identity/worktree, bounded retries/timeouts/concurrency, idempotency, checkpoint/recovery and observable state. No broad terminal/network exposure, credential capture, account-sharing, quota evasion or silent paid API fallback. Isolate any organization-owned device from personal workloads unless independently authorized.

## Workflow library (templates, not installed engines)
| ID | Template | Required delivered artifact |
|---|---|---|
| P01 | Product: goal -> PRD -> functional MVP -> review | Runnable MVP |
| P02 | Design: MVP -> screen inventory -> Stitch -> design contract -> implementation -> visual QA | Reviewed design + functioning UI |
| P03 | Release: reviewed commit -> build -> smoke -> preview -> approve -> rollout | Stable URL, version, rollback |
| P04 | Scientific research: question -> literature -> protocol -> data -> experiments -> review | Reproducible report and evidence |
| P05 | Statistics: validate data -> EDA -> analysis -> sensitivity -> interpretation | Notebook, metrics and assumptions |
| P06 | Academic learning: sources -> transcript -> study guide -> exercises -> schedule | Source-grounded study package |
| P07 | Knowledge: authorized sources -> provenance -> index -> retrieval | Versioned searchable catalog |
| P08 | Data engineering: ingestion -> transform -> quality -> publish | Validated dataset/manifest |
| P09 | Creative: brief -> production -> critique -> export | Reviewed media asset |
| P10 | OSS maintenance: upstream -> inspect -> test -> review -> update | Audited upgrade PR |
| P11 | Infrastructure: inventory -> qualify -> configure -> verify | Runtime evidence, rollback |
| P12 | Project audit: inspect -> gap analysis -> priorities | Evidence-linked backlog |
| P13 | Documentation: source -> draft -> verify -> review | Versioned document |
| P14 | Opportunity research: search -> evidence -> comparison -> decision | Cited recommendation |

Each project has a private manifest: repo IDs, division/tags, active/paused status, priority, desired outcomes, template versions, approved worker/tool scopes, data classification, budget, owner gates, evidence links. No percentage inferred from repo count. Eight proposed divisions: Infrastructure, Software, Academia, Research, Torah/Knowledge, Data, Creative, Utilities. Priorities P0 critical, P1 active, P2 background, P3 parked; actual assignments remain owner decisions.

## Delivery sequence
V0.1 — qualify current control center and agent/mobile adapter; deliver real phone-to-personal-worker session (same task from desktop and phone, reconnect).
V0.2 — reuse existing dashboard; import repository metadata privately, show truthful job state, responsive mobile UI, authenticated access and rollback.
V0.3 — catalog MCP/CLI capabilities with project-level authorization and persistent task queue; first approved workflow from mobile.
V0.4 — software pilot: reviewed MVP -> preview deployment -> installed mobile experience, separate from design polishing.
V0.5 — Stitch pilot: import sanitized MVP screens, freeze design contract, implement without replacing functional contracts, compare screenshots, regression tests.
V0.6 — scientific pilot: pinned data/code, reproducible analysis, independent method review, deliver report.
V0.7 — resource/plan accounting and routing: measured availability, quota evidence or unknown, cost cap, pause on exhaustion.
V0.8 — upstream maintenance workflow with upgrade rehearsal and rollback.
V0.9 — multi-device/multi-agent continuity with bounded concurrency.
V1.0 — integrated product acceptance. Later versions do not block the first mobile release.

## Cycle 001 — start here (read-only first)
A0 (#18/#30): reconcile current maintenance/gateway baselines and delivery evidence. Inspect current reviewed UI and project-scoped MCP authorization before any modification. Record exact commits, state, blocker, and next action. Do not create competing desktop manager.
A2 (#20/#17): inventory supported installed CLIs without secrets; compare Happy/Paseo on license, upstream activity, SDK/MCP, mobile pairing, relay, supported subscription authentication and reconnect. Record evidence and choose one only after hands-on test; use disposable repo and synthetic task. Do not start unattended agents yet.
A4 (#22): catalog existing accessible connectors and required capabilities; classify read/write scope, authentication, trust and transport. Prefer existing gateway over one per tool; remote/mobile access is a separate approval gate.
A1 (#19): inspect existing dashboard, propose smallest mobile responsive screen for job list, progress, artifacts and approvals; no parallel replacement UI.
A5/A6 (#23/#24): inventory authorized personal runtime resources and availability, no scans of unrelated hosts, no installation until reviewed; track plan limits as unknown unless verified.
A7/A8 (#25/#26): define portable workflow contracts, checkpoint/idempotency and first research/design fixture; do not duplicate existing shared modules.
A9 (#27): independently verify evidence, security and mobile acceptance; report failed/skipped gates rather than claiming success.
Existing workstream branches and ownership are preserved. No actual agents are launched by this charter.

## Acceptance of first useful slice
- Owner opens mobile interface and can see actual authorized project/job state, submit a bounded harmless task and receive real output.
- Exact worker/provider/model identity and subscription eligibility verified; no extra billing.
- Disconnect/reconnect or service restart recovers persisted state without duplicating side effects.
- Unauthorized tool/project requests fail closed; private records and secrets are not published.
- Evidence includes exact code version, executed test results, real device confirmation, observed deploy/update time, and rollback path.
- Public documentation does not include private repo inventory, account IDs, credentials, hostnames, device fingerprints or private research files.
- Independent review and owner approval precede production or main merge. Existing release restrictions, including any product-specific controls, remain in force.

## Initial discovery status
GitHub portfolio metadata was inspected and current Dvir Core maintenance coordination exists. A previous authorized local terminal probe demonstrated a working macOS connection and availability of basic package tooling; this is not proof of agent login, installed mobile client, live orchestration, or remote reachability. Browser-based Autopilot is not an accepted runtime baseline. Actual inventory and provider quotas remain to be verified in private. No installations, new forks, billing changes or public endpoints were made by this planning update.

References for evaluation (not dependency selections): https://github.com/slopus/happy ; https://github.com/getpaseo/paseo ; https://github.com/activepieces/activepieces ; https://github.com/n8n-io/n8n ; https://github.com/google-labs-code/stitch-skills ; https://github.com/docker/mcp-gateway ; https://github.com/PrefectHQ/prefect ; https://github.com/renovatebot/renovate .
