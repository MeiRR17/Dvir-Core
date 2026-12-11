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

## Claude quota admission — supersedes preflight-only gate

Anthropic's official documentation (https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans and https://support.claude.com/en/articles/12466728-troubleshoot-claude-error-messages) states that disabling usage credits limits Claude and Claude Code to included subscription usage, with an error at exhaustion. On the owner's personal Pro account, credit use and auto-reload were confirmed disabled. The trusted controller retains the 24-hour local billing attestation; it is not automatic provider-side verification. Reconfirm after expiry or any account settings change. Unknown preflight percentages remain unknown; the runtime may issue a bounded native Claude Pro turn relying on the provider-enforced hard stop, not on invented telemetry. Known adverse evidence is never waived. API credentials, alternate providers, fast mode, automatic retries and model fallback are not allowed. Codex retains its existing fresh native quota gate.

Commissioning on the Mac after official Claude Code update to 2.1.341: exact requested and assistant-reported model claude-opus-5-5; exit 0; expected synthetic response received through MCP; native rate_limit_event status allowed, isUsingOverage false, overageStatus rejected. Eight offline policy tests passed. The provider's allowance of included usage and rejection of overage were observed for this turn, not a permanent guarantee if the account settings change. Unknown quota percentages are not presented as measured. No automatic retries on quota rejection. This is personal consultation only, not a public inference proxy.

## Dvir Workflow dashboard — commissioning candidate

Run the read-only preflight from the repository checkout with Python 3.11+:

```sh
cd ~/Documents/Projects/Dvir-Core
python3 gateway/commissioning_preflight.py
```

A missing state directory or ledger is reported as uninitialized, not as an installed or commissioned system. Resolve any blocked checks before proceeding. Review the checkout and branch independently. With explicit owner permission to initialize the local gateway state, start:

```sh
python3 gateway/dashboard.py
```

Open http://127.0.0.1:18766 locally. Stop the foreground process with Ctrl+C. Do not bind to a public address, expose via tunnel, or deploy to Vercel. No agent invocation is required to view the dashboard. The preflight does not establish provider authentication, free quota, port availability, or macOS commissioning. No automatic launch agent or package installation is included.

The dashboard exposes workspaces for overview, tasks, continuity, evidence, quality, delivery and access settings. Keep the private state directory outside the repository. Archive export and version registration require explicit local interaction. Never publish private screenshots or delivery packages. Synthetic CI screenshots are not owner data.

Release gates: Linux regression and Chromium integration, actual owner-authorized macOS commissioning, end-to-end local evidence/ZIP validation, and separate approval before any merge. A cancelled macOS job is not a pass. 

### Isolated end-to-end smoke test

Before touching the owner's local state, run:

```sh
python3 gateway/commissioning_smoke.py
```

This starts a separate Python subprocess with a temporary HOME, synthetic plan and screenshot, and a dynamically allocated loopback port. It exercises the dashboard and snapshot, rejects invalid Host/Origin/CSRF requests, saves and reloads a delivery ZIP, validates its stored digest, and confirms the synthetic plan remains a draft. The subprocess and temporary state are cleaned up. No provider calls are part of the test. A passing smoke test is not commissioning of the actual Mac or approval for production use. The smoke test is also included in the evidence regression suite.

### Explicit managed dashboard lifecycle

From the checked-out candidate branch, with the local owner's approval:

```sh
python3 gateway/commissioning_preflight.py
python3 gateway/workflow_lifecycle.py start
python3 gateway/workflow_lifecycle.py status
python3 gateway/workflow_lifecycle.py health
python3 gateway/workflow_lifecycle.py stop
```

The managed server uses the fixed loopback address http://127.0.0.1:18766 and an owner-only Unix-domain control socket in the private runtime root. Start is idempotent for the already managed instance. Stop requests shutdown through the socket, never by killing a PID found in a file. Status describes the managed instance only, not an independently launched foreground server. Health checks the HTTP landing page and instance identity; it does not validate provider credentials, quota, or all workflow functions. A port conflict blocks startup; do not terminate an unrelated listener automatically. Keep the runtime root path short enough for the platform's Unix socket limit.

No launch-at-login service, upgrade, or rollback is installed automatically. Do not run the foreground dashboard and managed dashboard concurrently. No private runtime data is transferred to GitHub. Actual Mac commissioning and owner approval remain separate release gates.

### Reviewed code release staging and rollback

The release manager does not pull, merge, push, or automatically restart anything. Fetch the approved development branch into the existing checkout using the normal authenticated Git workflow. Review the exact full commit SHA and its CI evidence before running the staging command. The origin URL is restricted to MeiRR17/Dvir-Core; the candidate must be reachable from the local origin/feature/agent-gateway-subscription-only tracking ref. That ref is not independently authenticated or refreshed by this tool.

```sh
python3 gateway/release_manager.py stage FULL_REVIEWED_COMMIT_SHA --approved-reviewed-commit
python3 gateway/workflow_lifecycle.py stop
python3 gateway/release_manager.py select FULL_REVIEWED_COMMIT_SHA
python3 gateway/release_manager.py start-selected
python3 gateway/workflow_lifecycle.py health
```

The staged gateway tree is stored privately, separately from the Git checkout, and its local file digests are checked before selection and startup. At most five releases are retained; no automatic deletion. The candidate runs the isolated smoke test under a temporary HOME. This is not a security sandbox for arbitrary untrusted code: only explicitly reviewed commits may be staged. No CI result is automatically fetched or certified.

To return to the previous selected code release:

```sh
python3 gateway/workflow_lifecycle.py stop
python3 gateway/release_manager.py rollback
python3 gateway/release_manager.py start-selected
python3 gateway/workflow_lifecycle.py health
```

Rollback changes the selected code only; it does not restore databases or reverse data migrations. The first selection has no previous release. Verify state-schema compatibility before switching. Do not run a foreground or unmanaged server concurrently, and do not change code while requests are still in flight. The actual Mac has not been commissioned by this procedure.

### Private cold backup and isolated recovery

Stop the dashboard and **all** other writers, including active agent/controller processes, before backup. The tool checks the managed dashboard socket, rejects SQLite sidecars and detects changes to the enumerated source files; it cannot independently prove that all writers are stopped or guarantee a transactional snapshot across multiple ledgers. Use a private owner-only backup directory outside the runtime root.

```sh
mkdir -m 700 "$HOME/dvir-backups"
python3 gateway/workflow_backup.py create "$HOME/dvir-backups/workflow.zip" --all-writers-stopped
python3 gateway/workflow_backup.py verify "$HOME/dvir-backups/workflow.zip"
python3 gateway/workflow_backup.py recover "$HOME/dvir-backups/workflow.zip" --destination "$HOME/dvir-backups/recovered"
```

The backup covers plan JSON, evidence artifacts, and the evidence, handoff, remediation and delivery-history SQLite ledgers. It excludes agent sessions, work directories, billing attestations, account configuration, and code releases. Included plan prose and evidence may themselves contain private information; the archive is not encrypted or safe for public sharing. The 768 MiB source data and 10,000 file limits fail closed. Existing backups and recovery destinations are never overwritten. Recovery validates file hashes and SQLite quick_check in a separate directory; it does not activate recovered data, prove semantic consistency across ledgers, or restore the original runtime. Internal hashes do not authenticate the backup creator.

### Synthetic screenshot bundle verification

For CI runs with the four-image bundle enabled, download the artifact ZIP from the exact GitHub Actions run and retain its GitHub-reported SHA-256 separately. Validate without extracting:

```sh
python3 gateway/screenshot_bundle.py downloaded.zip --commit FULL_COMMIT_SHA --run-id RUN_ID --archive-sha256 EXPECTED_ZIP_SHA256
```

The validator accepts the exact historical four-image schema or the expanded eight-image schema (including quality, continuity, delivery and diagnostics), plus their two manifests, checks bounded ZIP members, the run and commit metadata, individual image digests and header dimensions. A matching externally obtained archive digest establishes consistency with that digest, not independent authentication of the creator or proof of a successful owner Mac deployment. PNG header validation is not full image decoding. The files depict isolated synthetic fixtures, not the owner's project data.

### Visual development history

Compare two verified CI screenshot archives without extraction:

```sh
python3 gateway/visual_history.py --older older.zip --older-commit OLD_SHA --older-run OLD_RUN --older-sha256 OLD_ARCHIVE_DIGEST --newer newer.zip --newer-commit NEW_SHA --newer-run NEW_RUN --newer-sha256 NEW_ARCHIVE_DIGEST
```

Use full commit hashes, exact run IDs, and the independently obtained GitHub artifact digests. The report distinguishes identical bytes, changed bytes, changed dimensions, newly captured views and views not captured in the newer bundle. Changes may reflect timestamps, fixture differences, rendering environment or layout; they do not establish UX improvement or regression. The report does not compare decoded pixels or authorize release.

### Offline visual comparison

Use the same six commit/run/archive-digest arguments and two archive paths as visual_history.py, but call `python3 gateway/visual_comparison.py ... --output comparison.html`. The HTML embeds the verified PNG bytes and provides side-by-side collapsible workspace comparisons, including explicitly absent historical captures. It requires both expected archive hashes, never overwrites the output, contains no executable script, and requests no external resources. Open the output locally. Byte differences are not visual regression or quality scores.
