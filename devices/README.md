# Dvir device fleet — local-first enrollment

## Roles
- Home server: MacBook Pro; existing Agent Gateway and subscription CLI sessions; device owner must restore existing connector if it reports Session terminated.
- Mobility: MacBook Air; separate local executor, same Git revision; independent local desktop MCP when supported.
- Windows worker: Windows/WSL; enroll only when the device is available.
- DR: future disaster recovery node; platform to be confirmed, not assumed.
- Galaxy Android: USB ADB initially; wireless debugging only with explicit device pairing on trusted LAN. No paid Play Console account needed for ADB testing.
- iPhone: Shortcuts and compatible iPhone Mirroring, personal developer testing subject to Apple restrictions. No claim of unrestricted or unattended system control.
- NAS: future storage/backup; not required for current setup.

No Tailscale, public SSH/ADB/VNC ports, GitHub-based remote command polling, secret uploads, or automatic paid services. GitHub distributes reviewed code only. Device registration and permissions are local. A desktop-only plugin does not provide web/mobile remote access. Private remote connectivity requires a separately supported authenticated transport and must be tested.

## First enrollment (macOS)
On the target Mac, obtain the feature branch into a fresh checkout or fast-forward the existing clean checkout. Do not overwrite other work or switch dirty branches.
```sh
mkdir -p "$HOME/Documents/Projects"
git clone --single-branch --branch feature/agent-gateway-subscription-only https://github.com/MeiRR17/Dvir-Core.git "$HOME/Documents/Projects/Dvir-Core"
cd "$HOME/Documents/Projects/Dvir-Core"
python3 devices/local-plugin/device_node.py enroll --role mobility
python3 devices/local-plugin/device_node.py status
```
For the Pro, use home-server instead of mobility; if checkout already exists use its reviewed branch and git pull --ff-only, never run clone over it. Python 3 and Git must be present. The enrollment only creates local node identity. The bundled local MCP is diagnostic/read-only and cannot execute arbitrary commands. No SSH or GUI permissions are enabled.

## ChatGPT Desktop
Open the checkout in ChatGPT Desktop Work/Codex, restart the desktop app if needed, select the Dvir Local marketplace from Plugins Directory, install Dvir Device Node if offered. Select it in a local thread and request device_status. Compare role, hardware and node identity to expected device. Availability must be verified per account/device; no public plugin submission. The current connector's server is a separate installation and remains unchanged.

## Acceptance gates
1. Restore the Pro connector and verify an actual local tool call; do not assume reconnect from repository changes.
2. Enroll Air and Pro separately, confirm distinct IDs and observed hardware; require explicit target before every execution.
3. Install and test local MCP with initialize, tools/list, device_status, inventory and gateway presence.
4. Add scoped execution and filesystem/GUI permissions after local verification; accessibility/screen recording and remote login require owner action on macOS. Never bypass OS protections or claim complete access.
5. Verify same-LAN authenticated SSH only if useful; use keys and restrict to authorized account; no router port forwarding. Off-LAN use supported connector only.
6. Verify rollback, cancellation, sleep/offline detection, restart/reconnect and private logs. No new jobs on ambiguous/stale targets.
7. Add Windows/DR/Android/iOS adapters separately after device pairing and permission tests.

## Commissioning status
The original Pro terminal MCP returned Session terminated twice. No changes were deployed on either Mac in this turn. This repository contains an initial diagnostic package and onboarding instructions, not verified device enrollment or control. Dashboard is intentionally deferred.

References: https://developers.openai.com/plugins/build/plugins ; https://support.apple.com/guide/mac-help/allow-a-remote-computer-to-access-your-mac-mchlp1066/mac ; https://developer.android.com/tools/adb ; https://developer.apple.com/help/account/basics/about-your-developer-account/ ; https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse

## Target-bound local checkout diagnostics (v0.2.0)

The device plugin now exposes device_checkout_diagnose(target_id, project). The controller must first call device_status and explicitly select the returned enrolled node ID. The helper rejects unenrolled and wrong devices before inspecting Git, rejects traversal and symlinked project roots, and checks that Git resolves to the selected direct checkout. It reports the current HEAD and whether tracked changes exist; it does not enumerate file contents, untracked files or diffs. Only use on trusted local checkouts. Git is invoked with fixed argument lists, optional locks disabled, inherited Git overrides removed, and fsmonitor disabled. No network or repository writes are requested; this is not a full OS sandbox. A successful status is not permission to execute later actions.

Run the offline suite with `cd devices/local-plugin && python3 -m unittest -v test_device_ops`. Six tests passed in a separate Linux test environment, with real temporary Git repositories and simulated target IDs: enrollment/identity validation, wrong-target rejection before Git, path traversal, symlink rejection, clean/dirty tracked state and inherited Git override rejection. The MCP dispatcher was updated on the branch; Mac enrollment, host-specific behavior, and desktop plugin discovery remain unverified. No need to resolve the Air's current ChatGPT login/filter issue to continue developing offline. Pro connector still reports Session terminated. No changes were deployed to either personal computer.

## Fleet task router — work package 03

`devices/router/task_router.py` implements a pure routing decision, not a transport or executor. The authenticated controller must supply observed device identities, role, fresh observation time, connection/verification status, capabilities, project availability, permitted operations and busy state. Do not construct these observations from model-generated text. Missing, stale (>60 seconds), future-dated, disconnected, unverified, busy, unauthorized or insufficient devices are excluded. Duplicate identity or a tie at the best role rank blocks selection. An explicit target never falls back. A selected result explicitly sets execution_authorized=false; the executor must verify identity and scoped authorization again at dispatch.

Default preference is mobility then home-server then windows-worker for development; home-server then windows-worker for model inference; storage then DR then home-server for backups. These are provisional policy choices, not observed device availability or permission grants. DR is not a regular development worker. Mobile adapters are not yet connected.

Verification: 12/12 Python unittest cases passed in an independent Linux environment on synthetic device observations. Git blob SHA comparisons confirmed that both committed source and tests exactly match the tested files (043bb5f76540f220192bca5516cdc4d2d49c5404 and 2260fe87e5caa58a3fe8e49d85ad833b0d490c7c). Run `cd devices/router && python3 -B -m unittest -v`. No real device selection, connection or execution occurred. No changes to the existing Gateway, billing policy, OS permissions or personal devices.

Next work package: central scoped permission manager and controller-owned observations, followed by freshness/recovery and queue integration. Dashboard and physical enrollment remain deferred.

## Scoped permission manager — work package 04

`devices/permissions/permission_manager.py` adds a private local SQLite authorization ledger. Each grant is bound to the exact enrolled-device UUID, project, operation, allowlisted action and SHA-256 plan hash. The trusted owner-side controller records actual consent and issues a grant for 1–3600 seconds. Unknown, mismatched, future-issued, expired, revoked and consumed grants cannot be used. The matching grant is consumed atomically in a SQLite transaction; concurrent callers cannot consume the same grant twice. Revocation applies to unconsumed grants only. This is not a cancellation mechanism for work already dispatched.

Allowed action categories in this initial policy: checkout.inspect (diagnostics), project.test and project.edit (development), model.run (model-inference), backup.create (backup). These names are not shell commands, filesystem grants or permission to share data with providers. There is no arbitrary shell, merge, publication, payment or permission-escalation action. Grant issuance is not exposed through MCP; the owner approval string is a controller record rather than independent human authentication. The local ledger requires a private directory and private database. A process with equivalent local user privileges can still access that user's data; this is not an OS sandbox.

Verification: 10/10 unittest cases passed in the independent Linux test environment, including 16 simultaneous claim attempts with exactly one successful consumption, persistence across ledger instances, scope mismatch, expiry, revocation and invalid grant rejection. Exact tested Git blobs: f646c4aedf3cc2d7710a28aa2c8c69acb895e70f and b649a3848f3b5511068958f2cc1f4afcbf2217e2. Run `cd devices/permissions && python3 -B -m unittest -v`.

Router and ledger are separate tested components, not yet integrated into dispatch. A selected route is never authorization. Future dispatch must recheck fresh authenticated target identity, verify an actual approved plan digest and exact action arguments, consume the appropriate grant immediately before execution, and record execution evidence. No live device enrollment, OS permission changes or private project execution in this work package. Next: authenticated controller-owned device observations and health/freshness tracking.

## Device health registry — work package 05

`devices/health/device_health.py` provides a controller-owned in-memory device registry and projection to the existing task router. Registration fixes the device UUID, role and permitted operation categories. A trusted transport adapter must supply the authenticated peer identity; the registry does not implement transport authentication. Each probe has a single outstanding random correlation token with a 15-second lifetime. The response must identify the registered node and role, and contain valid capability and project lists. Controller monotonic receipt time, not a remote timestamp, controls the 60-second freshness window. Duplicate registrations, wrong peer, stale or replayed probes and malformed responses are rejected. Explicit disconnection clears outstanding probe and busy state. Clock rollback clears observations and pending probes. Controller-owned busy state starts unknown; device reports cannot grant permissions. A received load-per-CPU value is informational, not an automatic busy classification. No response does not establish sleep; no hardware power-state measurement has been implemented.

The registry projects current observations into the actual existing router using the same clock, excluding disconnected, stale, busy or unknown devices. Successful routing is still a recommendation, not permission to execute. This component is in-memory and requires a fresh registration/probe after restart. Live authenticated adapters, periodic scheduling, real telemetry collection, persistence, dispatch and permission consumption remain to be implemented. No background process, new network listener, OS permission changes or personal device access occurred.

Verification: 12/12 unittest cases passed in a separate Linux environment using synthetic device identities, simulated monotonic time and the exact existing router (Git blob 043bb5f76540f220192bca5516cdc4d2d49c5404). Tests include concurrent probe consumption (one of 16 accepted), peer/role mismatch, stale and disconnected observations, clock rollback, permission injection rejection, busy routing and malformed load. Exact committed tested blobs: 66b2fa80d90155fff4c2ebbca1bd2f9458cf7cdf and 6a641bd210834d83544f798cacadc45929b4bb72. Run `cd devices/health && python3 -B -m unittest -v`. Next: Connection Recovery, bounded retry/backoff and invalidation on transport failure. Physical enrollment and dashboard remain deferred.
