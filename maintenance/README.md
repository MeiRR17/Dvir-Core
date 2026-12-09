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
