# Local MCP adoption
Pinned npm dependencies and lockfile. Install with npm ci --ignore-scripts --no-audit --no-fund.
Run python3 smoke.py to verify stdio initialization and tool discovery.
Playwright additionally opens the local dashboard in isolated headless Chrome.
Chrome DevTools is isolated and usage statistics disabled.
Context7 documentation requests may use external network; no private account is connected.
Repomix is confined to a temporary directory in the smoke check.
These are tested local adapters, not yet registered with the authenticated gateway.
Do not expose raw MCP services publicly or connect to personal browser profiles by default.

Peekaboo: run `python3 peekaboo_smoke.py` to verify local stdio discovery,
screen enumeration, Spaces enumeration and permission status. No tool
that changes the desktop is invoked; neither foreground nor temporary
clipboard permission is requested. Screen Recording requires normal macOS
user consent. The unrestricted tool catalog is not forwarded by the gateway.

## Scoped local productivity adapter
Four fixed read-only operations expose aggregate overview, service state,
resource observations and tool evidence. Call through the existing
authenticated terminal transport using the already-installed MCP interpreter:
```sh
printf '%s\n' '{"tool":"productivity_overview"}' |
  "$HOME/.local/share/dvir-local-terminal/venv311/bin/python" integrations/mcp/scoped_call.py
```
Run verify_scoped.py with the same interpreter for actual commissioning.
No raw tool forwarding, arbitrary paths, commands, external URLs, credentials,
or prompts. The adapter reads only the fixed loopback dashboard API and
refuses redirects. It is separate from the unified provider gateway, not
registered in the original direct ChatGPT connector catalog. No new listener.

The four readers were also registered in the active local Gateway branch
feature/agent-gateway-subscription-only at commit 9481d72. The standalone
adapter remains available. Unified stdio catalog: 34 tools; agent-only
stdio catalog: 26 tools. Direct ChatGPT connector discovery remains unchanged.
Both entry points now consume the canonical shared/dvir_productivity.py
inside their own checkout. The shared-only commit was cherry-picked into
the Gateway branch. planning/shared_parity.py compares exact shared files
against the approved local Gateway branch before deployment.
No changes to provider admission, billing policy, or original terminal source.

## Isolated browser acceptance
Run the fixed commissioning suite with the existing MCP interpreter:
```sh
"$HOME/.local/share/dvir-local-terminal/venv311/bin/python" integrations/mcp/browser_acceptance.py
```
Both pinned adapters navigate a temporary loopback fixture, inspect its
accessibility tree, click a fixed link, verify a PNG screenshot, and read
the local Refine overview. Only aggregate evidence is retained. Temporary
home/profile/fixture/screenshots are removed. Playwright uses a short
temporary socket path to satisfy macOS Unix socket limits. Chrome DevTools
disables usage statistics, CrUX lookups, caller JavaScript evaluation and
file navigation; its allowed URL patterns are restricted to the fixture
and dashboard. Playwright uses allowed origins. These controls are not an
OS sandbox; raw MCP tools are not forwarded to the Gateway. No personal
profile is attached. A4-03's browser acceptance tests passed, while the
A4-02 security dependency remains open.

## Scoped code and documentation acceptance
Run `code_acceptance.py` with the existing MCP interpreter. It exercises
three fixed operations without forwarding raw tool catalogs:
- Serena: temporary Swift fixture, installed SourceKit-LSP, project
  read_only=true, fixed context exposing only get_symbols_overview and
  find_symbol. Source hash verified unchanged. No LSP download needed.
  SERENA_USAGE_REPORTING=false explicitly disables usage reporting.
- Repomix: temporary synthetic Python repository, explicit include list
  and ignore patterns, native sandbox, output readback, and an existing
  sibling file rejected by the path scope guard.
- Context7: one generic public React useState documentation query, no
  API credentials or private project content.
Temporary artifacts are removed; only aggregate evidence is retained.
Failure results are recorded and the runner exits nonzero. These tests
do not establish OS-level sandboxing or authorize private repo access.
A4-04 and A4-05 remain partial until the A4-02 dependency is accepted.
