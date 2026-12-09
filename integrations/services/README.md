# Dvir-Core local services
The dedicated Colima profile is `dvir-core` (2 CPUs, 4 GiB memory, 24 GiB data disk, no host mounts, VZ virtualization, no default Docker context switch). No auto-start.
`python3 control.py prepare SERVICE` resolves and pins an ARM64 manifest and validates a per-service Compose file in private local state. `start SERVICE` starts one allowlisted service, then validates loopback-only binding and HTTP readiness; `stop SERVICE` preserves volumes. `status SERVICE` reports engine state. No personal files, Docker socket, host mounts, or public tunnel. Application-specific initial setup/authentication, actual integration, and backup are separate acceptance gates. Open WebUI begins without model-provider connections; SearXNG sends user searches to configured external engines; Activepieces uses personal/testing mode, not production.
Sources:
- https://www.activepieces.com/docs/install/options/docker
- https://docs.paperless-ngx.com/setup/
- https://docs.searxng.org/admin/installation-docker.html
- https://docs.openwebui.com/getting-started/quick-start/
- https://github.com/louislam/uptime-kuma
