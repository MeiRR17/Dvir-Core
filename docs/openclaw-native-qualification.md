# OpenClaw native qualification

2026-12-19 — macOS arm64, OpenClaw 2026.12.16 (012a457), isolated Node 26.15.1 runtime. Official Node archive SHA-256 matched. CLI exited 0 without the earlier runtime warning.

Gateway foreground qualification: port 19081, loopback IPv4 and IPv6 listeners verified using lsof, token authentication, Tailscale off. HTTP /health returned 200. Authenticated CLI gateway health exit 0; deliberately invalid token exit 1. Ollama local API reported 11 models.

State and installation are temporary; no launchd service installed. No credentials or absolute private paths recorded. No agent inference, provider integration, or MCP server qualification yet. Existing checkout branch was left unchanged.
