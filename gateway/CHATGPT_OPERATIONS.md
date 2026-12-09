# ChatGPT operations

The Mac-local gateway is accessed through the existing authenticated Dvir Local Terminal connector. Use the repository checkout at ~/Documents/Projects/Dvir-Core and its call_mcp.py bridge. The local unified launcher exposes 30 tools; direct ChatGPT connector discovery still exposes the original eight. Do not assume every chat has the connector.

Default: ChatGPT handles routine work. Escalate to pinned Opus 5.5 and GPT-6.2 Astra only for explicit or justified deep planning/review. Use official subscription authentication, no paid APIs, no credit purchase, no automatic model substitution. The owner billing attestation expires after 24h; official switches are not independently readable. Runtime stops on adverse quota events; this is not a guarantee against changed account billing settings.

Tools:
- workflow_status: readiness, model pins, billing attestation, recent task history and local project inventory.
- workflow_plan: project, goal, context, scope (public or synthetic), effort (high or xhigh). Returns a reviewed plan or explicit blocked/invalid/changes_required status. At most two review cycles; does not automatically approve or execute. Do not supply private project content, secrets or personal files. Project inventory is not authorization.
- workflow_audit: bounded Dvir-Core audit with predetermined sandboxed regression checks. No arbitrary generated commands.
- plan_get / plan_next / plan_claim / plan_finish_step: controller-managed execution after scoped authorization; verify actual test results. Review alone grants no action permission.
- agent_task_status / agent_task_output / agent_cancel: status, output and cancellation for gateway-owned individual tasks.

Commissioning: local unified MCP advertised 30 tools and the status request succeeded through the existing ChatGPT bridge. A live Opus planning test returned five detailed steps with additional commands and on_failure fields. The strict schema correctly blocked it; normalization now preserves those two recognized descriptive fields inside action, never runs them, and rejects unknown fields. The exact saved response was successfully normalized and validated. The newly added one-request workflow has not yet completed a fresh live reviewer round after the fix. Prior live cross-provider audit passed on the existing bounded orchestrator. Codex model selection is confirmed by configured context rather than independent backend attestation. No main merge or public listener.

For future conversations: when the connector is available, invoke the bridge rather than asking the owner to copy prompts. When unavailable, report the limitation. Do not claim universal availability across chats or unattended execution.
