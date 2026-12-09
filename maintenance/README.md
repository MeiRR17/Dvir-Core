# Local macOS maintenance

Run with system Python 3 from the Mac through the existing authenticated terminal connection. No new network listener, credentials, sudo, TCC edits, Gatekeeper bypass, or Tailscale. User authorization is required for installation and configuration changes. Protected macOS consent remains interactive.

Examples:

```sh
python3 maintenance/macos.py status
python3 maintenance/macos.py verify rectangle
python3 maintenance/macos.py install rectangle
python3 maintenance/macos.py launch rectangle
python3 maintenance/macos.py rectangle-configure
python3 maintenance/macos.py rectangle-preferences
python3 maintenance/macos.py rectangle-rollback SNAPSHOT_ID
python3 maintenance/macos.py permissions security
python3 maintenance/macos.py permissions accessibility
```

The package allowlist contains Rectangle, AltTab and DockDoor only. Launch checks code integrity and Gatekeeper first. An accepted command-line assessment is not a guarantee of notarization or absence of malware and does not replace a graphical approval. Configuration snapshots cover only the six managed Rectangle keys; restart Rectangle after applying or restoring them. Audit records and snapshots stay local in ~/Library/Application Support/Dvir-Core/maintenance. Audit success for verify means the check executed; inspect the returned exit codes. No automatic upgrades, uninstall, GUI clicking or permission grants are implemented. The existing gateway is unchanged; call this CLI through the already connected terminal.


## Targeted desktop controls

Use the already authorized graphical session; no new privileges are granted.
```sh
python3 maintenance/desktop.py health
python3 maintenance/desktop.py chrome-window-count
python3 maintenance/desktop.py chrome-activate
python3 maintenance/desktop.py rectangle-resolve-tiling
```
The last action requires a matching Rectangle tiling conflict dialog and changes
only the window tiling preference. It never confirms protected OS consent.
No arbitrary GUI scripting endpoint is added. The CLI is not a separately
registered MCP tool. The existing authenticated terminal can invoke it.

## Chrome workspace and screen capture

Ask the assistant to run the following through the existing local terminal:
```sh
python3 maintenance/workspace.py inspect
python3 maintenance/workspace.py plan
python3 maintenance/workspace.py tile
python3 maintenance/workspace.py rollback --snapshot SNAPSHOT_ID
python3 maintenance/workspace.py capture
```
Layouts support one to eight Chrome windows, using detected visible display frames.
The current five-window configuration uses four on the external monitor and one
on the laptop. Geometry is verified after applying, including no overlapping
windows, with up to eight pixels of tolerance for native frame constraints.
Previous bounds are saved locally before mutation; failed verification attempts
restore those bounds. The screenshot smoke test captures the primary screen
locally and removes the file by default. Explicit --keep retains a private local
file. No image upload, continuous capture or visual interpretation is implemented.
This is targeted desktop automation, not unrestricted GUI or security consent.

## External display policy (opt-in)
```sh
python3 maintenance/external_workspace.py tile
python3 maintenance/external_workspace.py page --page 2
python3 maintenance/external_workspace.py status
python3 maintenance/install_external_agent.py
python3 maintenance/install_external_agent.py uninstall
```
Only windows belonging to the external display are managed; laptop windows are
not modified. Up to eight are displayed per logical page. Additional pages use
minimized Chrome windows, not native macOS Spaces. The user LaunchAgent observes
display and membership changes every 15 seconds and preserves known external
window IDs across unplug/replug. On disconnect it minimizes managed Chrome
windows; it does not quit Chrome, close tabs, or modify other apps. On reconnect
it reapplies the saved page. Native hotplug and overflow behavior require live
testing. If GUI permission is missing, stop the agent and request normal consent.

## Storage Manager (read-only)
Run via existing local terminal:
```sh
python3 maintenance/storage.py --targets exports deliverables scratch uv --seconds 5 --duplicates
python3 maintenance/storage.py --targets ollama music-models huggingface projects --seconds 10
```
Each target has a time budget; results may be partial. Reports are private local
JSON files under Application Support/Dvir-Core/maintenance, not Git. Duplicate
analysis is restricted to production outputs/scratch, skips symlinks and hard
links, uses size and sample filters then verifies SHA-256 content; hashes are
bounded by a 2 GiB read budget. APFS clones, references, and actual reclaimable
disk bytes are not determined. Modification age is not proof of disuse.
No deletion, move, model removal or automatic cleanup is implemented. Review
candidate references and active jobs before any separate approved cleanup.
