# ADR 0002 — Dvir Agent Gateway: subscription-only, fail closed

Status: proposed; discovery completed, live inference and integration not accepted.
Date: 2026-12-09

## Decision
Dvir Core is the policy/control plane. Retain the existing authenticated local terminal MCP. Prefer the official, unmodified Claude Code CLI and Codex App Server/CLI for personal, user-directed work. Do not install OpenClaw. Evaluate a pinned Claw Orchestrator standalone release as a possible reusable session runtime, but do not expose its unrestricted MCP interface or launch agents before source and permission review. Prefer native provider-specific controls if the wrapper cannot guarantee policy enforcement. No Tailscale, public listeners, direct provider API keys, OAuth token extraction, credentials forwarding or subscription resale.

## Evidence and alternatives
- https://github.com/Enderfga/claw-orchestrator — MIT; standalone CLI/MCP/ACP; session management, fan-out, councils, checks, Codex app-server. Native dependency and peer dependency installation require review; council default permission bypass is unsuitable. Spend estimates/caps are not authoritative subscription quotas. Pin and inspect release before any install.
- https://docs.openclaw.ai/tools/acp-agents — broader ACP/chat channel infrastructure; duplicates existing transport and adds security/maintenance surface. Not needed for a ChatGPT-driven personal coding workflow.
- https://developers.openai.com/blog/codex-as-a-platform — native exec, SDK and app-server; prefer app-server for persistent threads, model list, usage and approvals. Codex CLI/SDK are Apache-2.0.
- https://code.claude.com/docs/en/overview and https://code.claude.com/docs/en/legal-and-compliance — native CLI supports personal scripting. Do not create a third-party inference proxy or offer Claude.ai login to other users. Agent SDK is not a substitute for checking the authentication and billing terms.
- https://agentclientprotocol.com — interoperability layer, not a quota authority. Consider only for future engines.
- https://github.com/crAK1644/orchestrator-mcp and https://github.com/ralphkrauss/agent-orchestrator — alternative local MCP runtimes; narrower consultation or daemon-based designs. Review supply chain, permissions and exact-model enforcement before adoption.

## Hard budget invariant
Incremental paid spend = 0. Official subscription authentication only. No API keys, metered fallback, paid resets, credit purchase, auto-reload, or automatic model substitution. No usage-credit consumption even if a balance exists. Require account-side billing controls to be verified before inference; a login status, an empty credit balance or a CLI cost estimate alone is insufficient. If usage telemetry is absent, stale, at a quota limit or indicates credits, stop admission. Claude lacks a verified machine-readable billing toggle in this discovery; manual official-account verification is required. Codex model catalog is not entitlement proof. A provider rejection must terminate the task, not retry against another engine. Check provider quota between turns and use conservative concurrency.

Provider instructions:
- https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans
- https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan
- https://help.openai.com/en/articles/12642688-using-credits-for-flexible-usage-in-chatgpt-personal-plans
- https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan

## Security
Allowlist canonical project roots, use clean Git worktrees, explicit model IDs, bounded turns and timeouts, read-only reviews, provider sandbox and no permission bypass, deny unapproved MCP/plugin/hooks/network access, no auto merge/publish. Only approved artifacts/diffs may be handed to a second provider. Store logs locally with restricted permissions; redact identifiers, secrets, private paths, prompts and personal data from public repository documentation. Use an allowlisted typed MCP facade; no raw orchestrator server exposure. A branch commit does not authorize publishing private data or merging main.

## Acceptance checklist
- [x] Existing terminal MCP connection and GitHub repository access.
- [x] Native CLI installations and subscription login methods discovered.
- [x] Codex app-server initialize/account/read/model/list/account/rateLimits/read tested without inference.
- [ ] Verify account-side overage and automatic reload disabled for both providers.
- [ ] Audit actual configuration, model entitlement, pinned runtime and permissions.
- [ ] Authorize Dvir-Core workspace in existing MCP before modifying its local deployment.
- [ ] Run minimal explicitly selected Opus and Astra turns, verify actual model and quota-only billing.
- [ ] Resume each provider session and verify streamed output/cancellation.
- [ ] Cross-review with only approved synthetic or public data.
- [ ] Test quota exhaustion/unknown/credit cases, model mismatch, sandbox escape attempts, no main merge.
- [ ] Expose constrained agent tools to ChatGPT; run the user-requested Opus research -> Astra review -> ChatGPT synthesis -> feature branch commit end-to-end.
No acceptance claim until all gates pass. The current repo's main tree is minimal; linked architecture documents were not present at discovery. No live gateway has been deployed.
