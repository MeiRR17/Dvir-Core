# A4 CYCLE-001 — connectivity implementation and research handoff

Baseline c1507142993c258d33cf128c9c29aafbdaf4e04c; architecture bb4294a5ce88521bc92a573196a0d9a920fca15c; issue #22.
Status: partial implementation, no deployment or remote authorization.

## Research decision
Retain Core gateway and A2/A8 authoritative job runtime. Docker MCP Gateway is the preferred candidate (MIT upstream candidate; exact release/license and isolated execution still require review); ContextForge alternative, FastMCP for typed adapters. MCP Registry, Docker catalog, GitHub registry, PulseMCP and Smithery are discovery sources, not trust authorities. No automatic install, no generic shell, no credential extraction/relay. ChatGPT plugins are independent auth surfaces; Codex, Claude and Gemini use their supported native client/auth paths. Custom ChatGPT MCP entitlement must be verified; do not make it the only client. See https://github.com/docker/mcp-gateway, https://github.com/IBM/mcp-context-forge, https://github.com/PrefectHQ/fastmcp, https://github.com/mcpjungle/MCPJungle, https://registry.modelcontextprotocol.io/, https://modelcontextprotocol.io/, https://developers.openai.com/, https://code.claude.com/docs/en/mcp, https://github.com/google-gemini/gemini-cli. No current upstream license audit claimed.

Machine-readable catalog: 81 entries; P0–P3 estimated priority; version null means unknown, pinned npm versions are repository declarations not live installed versions. License values are preliminary, not verified. All enabled=false; no project/account inventory, token or provider balance in public source. Auth, capability, permission and evidence are per entry. Costs must be zero incremental by default; vendor quota/entitlement unknown unless verified. Maintenance/security review required before qualification.

## Observed evidence, 2026-12-15
- GitHub connector read architecture, issue, branch and repository tree; native gh auth status succeeded without printing identity/token; fixed public Dvir-Core metadata returned public.
- Dvir Local Terminal returned exit 0 for bounded version and repository probes. Local git 2.50.1, Python 3.9.6; native Codex/Claude binaries detected, Gemini not on PATH. No model call.
- Docker CLI present; docker mcp version returned unknown command; default Docker socket unavailable; dedicated colima-dvir-core engine probe unavailable. Do not start engine or install plugin without appropriate qualification. No Docker gateway live tool qualification.
- Local checkout initially differed from maintenance; fetching maintenance commit succeeded. Existing npm binaries absent in inspected checkout; Python MCP import absent in both probed interpreters. Playwright/DevTools/Context7 prior acceptance evidence is historical, not a fresh runtime pass. No installation.
- Drive folder metadata search, Gmail label list, Calendar list, Vercel project list, Supabase project list and Neon project list returned structured responses through their existing ChatGPT connectors. No independent gateway OAuth or API credentials obtained. No write or deploy tests. Native provider integration remains blocked pending supported per-service authentication.
- Stitch, Mobile MCP, Jupyter, Corpora, and academic APIs are cataloged only; no live verification or private data access.

## Implemented boundaries
- Public candidate catalog MCP read tool on existing scoped stdio server; not deployed. No API v1.0 snapshot change.
- Trusted Core grant intersection with per-project binding, task/principal identity, expiry and revocation re-evaluated at invocation. No automatic qualification from the candidate registry. Not an OS sandbox or authenticated remote controller.
- Fixed public GitHub metadata adapter using official local gh; no arbitrary arguments or URLs.
- Typed runtime delegation interface submit/status/events/artifacts/cancel; validates IDs and cursors; no competing job store. Backend remains unbound until A2/A8 supply authoritative project-scoped runtime and atomic authorization/idempotency/sequence/reconciliation. Mock tests cannot prove live runtime.
- Existing scoped browser/code fixtures remain the only proposed browser paths. No caller URLs, no private browser profiles.
- Security: A9 must independently review trusted context construction, per-call/atomic grants, capability qualification, output and data egress, OAuth scopes, isolated execution and revocation. A3 owns authenticated transport; A8 owns workflow state; A2 owns runtime. No changes to active transport, service permissions or production.

## Acceptance / next gates
1. Verify exact commit and execute unit tests plus local fixed public GitHub read.
2. Qualify Docker release, source license, pinned binary, dedicated engine and synthetic isolated MCP handshake; fail closed on absence.
3. Re-run existing scoped browser and Context7 fixtures in approved isolated environment with installed pinned dependencies; no arbitrary forwarding.
4. Wire A2/A8 authoritative backend; verify durable submit, duplicate rejection, per-project ownership, replay, artifact receipt, cancellation request vs termination.
5. Obtain supported separate OAuth grants for Drive/Gmail/Calendar/Vercel/Supabase/Neon with read-only scopes; test minimal reads without exposing data.
6. A9 independently reviews negative tests and A3 transport before any remote deployment. No main merge.

## Executed acceptance evidence
Exact code commit: d6e77a74c010d3919652ef6baccbbdd10a69cc71. Isolated Git archive on authorized personal Mac, including shared/ dependency, Python 3.12.14. Command: python3.12 -m unittest -v test_capability_registry test_scoped_tools. Result: 9/9 passed, exit 0. Initial archive omitted shared/ and failed importing the pre-existing projection; corrected archive passed without source changes. Real native gh adapter returned visibility=public, default_branch=main, archived=false. Catalog load returned 81. No provider inference or new authorization. Unit tests exercise fake runtime delegation only; durable replay/ownership/idempotency and actual MCP stdio handshake remain unverified. No CI or deployment acceptance claimed.

## Supported authentication routes reviewed
Docker official docs confirm CLI installation is separate when Docker Engine is used without Desktop: https://docs.docker.com/ai/mcp-catalog-and-toolkit/mcp-gateway ; profiles and CLI: https://docs.docker.com/ai/mcp-catalog-and-toolkit/cli/ . Current machine failed the prerequisite probes; no installation or start performed.
Google OAuth scopes: https://developers.google.com/identity/protocols/oauth2/scopes ; Drive least privilege: https://developers.google.com/workspace/drive/api/guides/api-specific-auth ; Calendar: https://developers.google.com/workspace/calendar/api/auth . Independent consent and project data policy required. Supabase official project-scoped read-only mode and feature selection: https://supabase.com/docs/guides/ai-tools/mcp . Neon remote MCP supports project scoping/read-only grant context: https://github.com/neondatabase/mcp-server-neon . Native Vercel OAuth requires separate qualification. These are supported candidate routes, not completed logins.
