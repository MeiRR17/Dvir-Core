# Persistent runtime staging

CYCLE-031: copied the previously qualified Node 26.15.1 and OpenClaw 2026.12.16 installation into `~/.local/share/dvir-core/openclaw/runtime` and `app`. Both version commands passed from the new paths. Observed total size 950M. Existing temporary Gateway and benchmark were not stopped. No launchd service or persistent state migration yet. Next: stage isolated configuration and verify authenticated service lifecycle without disrupting active jobs. Keep loopback and token authentication, no paid fallback. No secrets in Git.
