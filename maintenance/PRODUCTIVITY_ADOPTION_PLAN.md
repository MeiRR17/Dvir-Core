# Dvir-Core productivity adoption plan

Date: 2026-12-09. Proposal, not an installation record. Preserve the working external-display LaunchAgent. No Tailscale, public listeners, credential storage, new paid services, blanket permission grants or destructive cleanup. All candidates require current upstream license, version, macOS 15 / arm64 compatibility and provenance checks before installation.

## Baseline measured on home Mac
- M1 Max, 64 GB unified memory; 175 GiB free, filesystem 91% used; swap about 19.5 GiB.
- Existing external workspace agent: 32 runs, last exit code 0.
- Git worktree, Karabiner-Elements, whisper.cpp, Ollama, Gitleaks are available; integration status separate.
- Do not auto-install or start heavy model/container services on this baseline.

## Candidate registry (original rank)
Stages: A = desktop foundation, B = agent/dev workflow, C = browser/workflow, D = resources and continuity, E = knowledge. "Alternative" means evaluate rather than run both by default.

| Rank | Tool | Stage | Intended role / gate |
|---:|---|---|---|
|1|Peekaboo|A|Inspect CLI/MCP and normal screen/accessibility consent; local capture by default|
|2|Hammerspoon|A|Display event callbacks; migrate only after parity with existing agent|
|3|Playwright MCP|C|Dedicated test browser, no default personal cookies|
|4|AeroSpace|A|Alternative workspace engine; no concurrent tiling takeover|
|5|Git worktree|B|Existing; isolated agent branches|
|6|Activepieces|C|Community edition; deferred container deployment|
|7|Chrome DevTools MCP|C|Dedicated development browser; private transport|
|8|tmux|B|Persistent terminal sessions, explicit session ownership|
|9|Serena|B|Scoped semantic repository tools|
|10|Context7|B|External documentation lookup; no private code submission by default|
|11|Agent Deck|B|Evaluate unified agent monitor|
|12|CodexBar|B|Read quota status without extracting credentials|
|13|cmux|B|Alternative agent terminal interface|
|14|Dagu|C|Local workflow orchestration; compare with Activepieces|
|15|Tab Session Manager|C|Explicit session backup; private local data|
|16|Claude Code Agent Monitor|B|Alternative telemetry adapter|
|17|GitHub MCP|B|Reuse current connector; scoped repository operations|
|18|SwiftBar|B|Optional menu-bar status frontend|
|19|Claude Squad|B|Alternative orchestration interface|
|20|Repomix|B|Scoped code export; secret exclusion|
|21|Espanso|A|Reusable snippets; no secrets|
|22|Maccy|A|Local clipboard; opt-in retention and sensitive exclusions|
|23|AltTab|A|Window previews|
|24|DockDoor|A|Alternative previews; avoid duplication|
|25|Karabiner-Elements|A|Existing; preserve user bindings|
|26|Stats|D|Local resource observations|
|27|SquirrelDisk|D|Read-only disk investigation before cleanup|
|28|LocalSend|D|Explicit LAN transfers|
|29|MonitorControl|A|External display controls if compatible|
|30|ActivityWatch|D|Optional local usage tracking, explicit privacy settings|
|31|Zotero|E|Research reference management|
|32|Docling|E|On-demand document conversion|
|33|MarkItDown|E|Lightweight document conversion; compare with Docling|
|34|whisper.cpp|E|Existing; local transcription on demand|
|35|Paperless-ngx|E|Deferred document service|
|36|Logseq|E|Local linked notes; assess overlap with current knowledge systems|
|37|SearXNG|E|Deferred private metasearch|
|38|Qdrant|E|Deferred local semantic index|
|39|Open WebUI|E|Review current license and deployment footprint|
|40|Ollama|E|Existing; do not auto-load models|
|41|Syncthing|D|Explicit folder allowlist, no broad home-folder sync|
|42|Restic|D|Encrypted backup, destination and restore test required|
|43|mise|B|Pinned tool versions; no automatic global replacement|
|44|just|B|Repeatable project commands|
|45|direnv|B|Reviewed environment files only|
|46|ripgrep|B|Fast repository search|
|47|fzf|B|Interactive lookup|
|48|zoxide|B|Directory navigation|
|49|Gitleaks|B|Existing; secret scanning before pushes|
|50|Uptime Kuma|D|Deferred monitoring service; no public admin exposure|

## Implementation sequence
1. Inventory actual executables, versions and existing connectors. Build a tool registry with provenance, license, install status, activation mode, permission needs, smoke test and rollback.
2. Desktop: keep current LaunchAgent; test Peekaboo in isolated local invocation; compare Hammerspoon display notifications; prove native/alternative workspace behavior on >8 windows before replacement. Never run competing tilers as owners. Test actual HDMI unplug/replug and preservation of laptop window.
3. Agent/dev: use worktrees, tmux, native quota reporting and read-only GitHub inventory. Select one dashboard/manager after comparing Agent Deck, cmux, Claude Squad and monitor adapters. Expose typed operations over existing authenticated connector; no new public server.
4. Browser: dedicated Chrome profile and synthetic/local fixture. Verify MCP handshake, navigation, inspection, screenshots and deterministic tests. Do not attach to personal browsing session by default. Add opt-in project labels and session restore.
5. Resource/continuity: observe memory pressure, swap, free disk and jobs; do not kill processes or delete files automatically. Define storage budget; validate backup restore and sync boundaries before enabling.
6. Knowledge: reuse existing whisper.cpp/Ollama, add document converters on demand. Defer container services until storage/memory reviewed. Keep private research local.
7. Workflow orchestration: compare Dagu and Activepieces against real local jobs, select one default scheduler, add retries, idempotency and audit logs. Avoid paid features.
8. Acceptance: every adopted capability has documented version, one realistic test, least privilege, clear owner, rollback and status. Pin dependencies, keep machine-specific data out of Git, and require explicit approval for permissions, new paid services, external publication and destructive changes.

Current decision: all 50 are candidates, not mandatory simultaneously installed services. This document changes no running configuration.

