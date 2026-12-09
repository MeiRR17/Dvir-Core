# Serena adapter
Install pinned dependencies with `uv sync --python /opt/homebrew/bin/python3.12 --no-install-project --locked`.
The proxy-tools source dependency requires an isolated standard build; do not disable build isolation.
Run `.venv/bin/python smoke.py` to test stdio tool discovery using a disposable HOME and no active project.
No language-server download or project mutation is part of this test. No external API credentials or public server configured.
Serena exposes powerful file and shell tools. Do not forward the full catalog to an unrestricted remote gateway. Restrict actual project use to explicit approved worktrees and permissions.
