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
