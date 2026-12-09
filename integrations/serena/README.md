# Serena adapter
Install pinned dependencies with `uv sync --python /opt/homebrew/bin/python3.12 --no-install-project --locked`.
The proxy-tools source dependency requires an isolated standard build; do not disable build isolation.
Run `.venv/bin/python smoke.py` to test stdio tool discovery using a disposable HOME and no active project.
No language-server download or project mutation is part of this test. No external API credentials or public server configured.
Serena exposes powerful file and shell tools. Do not forward the full catalog to an unrestricted remote gateway. Restrict actual project use to explicit approved worktrees and permissions.

Functional acceptance is implemented in ../mcp/code_acceptance.py. The
installed version supports project read_only and a custom fixed-tools
context, not a built-in read-only mode. The synthetic Swift test uses the
existing SourceKit-LSP and only two symbol readers. Explicit
SERENA_USAGE_REPORTING=false prevents the usage-report request. The first
attempt used an incorrect mode; a later initial test attempted usage
reporting but the TLS request failed. The final opt-out rerun passed.
