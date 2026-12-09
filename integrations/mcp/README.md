# Local MCP adoption
Pinned npm dependencies and lockfile. Install with npm ci --ignore-scripts --no-audit --no-fund.
Run python3 smoke.py to verify stdio initialization and tool discovery.
Playwright additionally opens the local dashboard in isolated headless Chrome.
Chrome DevTools is isolated and usage statistics disabled.
Context7 documentation requests may use external network; no private account is connected.
Repomix is confined to a temporary directory in the smoke check.
These are tested local adapters, not yet registered with the authenticated gateway.
Do not expose raw MCP services publicly or connect to personal browser profiles by default.
