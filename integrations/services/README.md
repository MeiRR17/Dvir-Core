# Dvir-Core local services
The dedicated Colima profile is `dvir-core` (2 CPUs, 4 GiB memory, 24 GiB data disk, no host mounts, VZ virtualization, no default Docker context switch). No auto-start.
`python3 control.py prepare SERVICE` resolves and pins an ARM64 manifest and validates a per-service Compose file in private local state. `start SERVICE` starts one allowlisted service, then validates loopback-only binding and HTTP readiness; `stop SERVICE` preserves volumes. `status SERVICE` reports engine state. No personal files, Docker socket, host mounts, or public tunnel. Application-specific initial setup/authentication, actual integration, and backup are separate acceptance gates. Open WebUI begins without model-provider connections; SearXNG sends user searches to configured external engines; Activepieces uses personal/testing mode, not production.
Sources:
- https://www.activepieces.com/docs/install/options/docker
- https://docs.paperless-ngx.com/setup/
- https://docs.searxng.org/admin/installation-docker.html
- https://docs.openwebui.com/getting-started/quick-start/
- https://github.com/louislam/uptime-kuma

## Dedicated VM commissioning
Docker Server 29.5.2 successfully started in the dedicated ARM64 guest.
The guest mount check found no virtiofs, 9p, or SSHFS host shares. The default
host Docker context remains unchanged. The guest image had a dangling
systemd-resolved stub symlink and no resolver service, causing registry pulls
to fail. `repair_guest_dns.sh` is a narrowly scoped, idempotent repair using
the guest's confirmed DHCP DNS address. It does not change the macOS resolver.
The original symlink is retained as /etc/resolv.conf.dvir-backup in the guest.
If rollback is needed, restore that symlink inside this profile only. The
script refuses unexpected resolver configurations.

### Activepieces commissioning
The 2 GiB application limit caused an OOM during initial PGLite initialization.
A 3 GiB limit and one worker were used successfully on the existing 4 GiB guest.
The interrupted database subsequently failed migrations, so a fresh named volume
was created for commissioning. The initial named volume and private Compose
backups were retained. The successful HTTP and container-health checks do not
yet establish that real workflows or account setup have been completed.

## Workflow commissioning
Dagu is the provisional local on-demand engine. The Automations page
runs a fixed dashboard-health job with disk reserve and API/workspace
checks and exposes recent audit records. No scheduler or new listener.
`python3 planning/workflow_retry_verify.py` tests one induced failure,
one retry and an idempotent replay on disposable synthetic data.
Activepieces has historical HTTP readiness, not a configured workflow
account. Do not start it by stopping an active unrelated service;
comparative real-job acceptance remains blocked on account setup.
