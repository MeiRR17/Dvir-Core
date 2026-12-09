# Dvir Agent Gateway — local commissioning

Personal, user-directed consultation only. ChatGPT is the default; external models are reserved for justified escalations. No paid API, credit purchase, automatic reload, quota reset, model fallback, public network listener, or Tailscale.

## Local installation
Checkout: ~/Documents/Projects/Dvir-Core (feature/agent-gateway-subscription-only).
Runtime state: ~/.local/share/dvir-agent-gateway/ (private permissions; never commit).
Use the existing Dvir Local Terminal MCP Python 3.11 virtual environment. No new package installation required.
Start a private stdio server with:
```sh
~/.local/share/dvir-local-terminal/venv311/bin/python ~/Documents/Projects/Dvir-Core/gateway/mcp_server.py
```
From the existing authenticated terminal transport, invoke a typed MCP tool:
```sh
printf '%s\n' '{"tool":"agent_list"}' | ~/.local/share/dvir-local-terminal/venv311/bin/python ~/Documents/Projects/Dvir-Core/gateway/call_mcp.py
```
Do not expose an HTTP endpoint. The existing connector retains its original tool catalog and launcher; the bridge is usable now. Direct first-class remote tool registration requires a separate connector refresh/configuration step.

## Commissioning results
- 7 offline policy tests passed on the Mac; runtime and MCP modules compiled.
- Actual MCP initialize/list and calls to list, health, usage, and blocked prompt verified.
- Codex native ChatGPT authentication and quota RPC succeeded; zero usage credits and ordinary quota available at the preflight.
- Actual MCP agent_prompt through the local native CLI returned the requested synthetic marker; a separate bridge invocation of agent_resume recalled the stored identifier, using the identical native session ID. Exit code 0 in both turns. Exact backend model identity not independently reported in exec JSON, so both tasks correctly marked completed_model_unverified.
- Claude native Pro authentication verified. Opus 5 earlier responded successfully; Opus 5.5 is pinned now but not commissioned. The native /usage interactive probe did not return reliable machine-readable data. The current policy blocks Claude when quota telemetry is unknown. Do not bypass it or extract authentication tokens.
- Private scope rejected in MCP. Scope labels require trusted controller classification; Codex read-only sandbox is not a complete read-isolation boundary. Do not submit secrets or unapproved project data. No project editing enabled.
- Account owner confirmed disabled credit switches in conversation. Local owner attestation expires after 24 hours; it is not a provider API verification. Billing state, fresh quota and explicit reason are required for admission.
- Still missing: independently verified exact model response metadata, reliable Claude quota source, actual Opus 5.5 invocation/resume, mutual review, task cancellation/streaming, stricter project isolation, direct connector tool registration, full end-to-end acceptance. Do not claim production-ready status.
No main merge. No private session IDs, raw prompts, account IDs or credentials in GitHub.

## Integrated local terminal MCP

The existing authenticated Dvir Local Terminal launcher can invoke `integrated_mcp.py`, which imports the unchanged original terminal server and adds the twelve Gateway tools. On 2026-12-09 the combined server was tested on the Mac: initialize, tools/list (20 tools), agent_list, agent_history, native git.status, unknown Claude quota, and rejection of undeclared arguments. The launcher was backed up and atomically updated only after the candidate passed tests. The running connection was not restarted. To roll back, restore the local pre-gateway launcher backup. Do not publish the state directory or local authentication details.

The currently connected ChatGPT client may still have its original eight-tool catalog. A newly initialized local server advertises all twenty; the existing bridge remains usable without waiting for connector refresh. First-class tool discovery in ChatGPT is not yet verified.

Claude native /usage was retried without sending an inference request; no reliable quota values were obtained. Official status-line rate_limits data may only become available after a first response. Preserve fail-closed admission: do not manufacture fresh telemetry, assume a quota is available, extract OAuth tokens, or enable paid usage. A fresh owner-observed official quota reading can support a future bounded commissioning path if implemented and explicitly documented; it is not currently an automatic quota source. Exact Opus 5.5 execution and cross-provider acceptance remain pending.
