# macOS workspace stabilization — 2026-12-10

## Verified on the connected MacBook Pro
- Original global external-workspace LaunchAgent remains disabled.
- Project Spaces and MacExplorer integration are active. Accessibility, named Music Space, external-display automation and menu hotkey survived a Hammerspoon configuration reload. Hammerspoon is registered as a login item.
- Layout policy now supports 1–12 windows, retains the 2×2 four-window layout, refuses geometries below minimum tile size, and invalidates its layout cache on display configuration events. Focus-only events no longer schedule an arrangement.
- 16 geometry cases passed in the real Hammerspoon runtime before installation. Installed source was verified against the committed Git blob. Tests calculate geometry without moving windows. Twelve simultaneous real windows, physical unplug/replug, full logout/reboot and macOS Space-ID changes have not been tested.
- A private local configuration snapshot was created and independently verified (7/7 file digests), containing the pre-update Hammerspoon, MacExplorer, Karabiner, launcher and power/preferences configuration. No user configuration, device UUIDs, credentials or personal file contents were committed.
- MacExplorer mouse integration was running, with no failures reported in its counters; no actual navigation event was exercised in this round. Karabiner selected profile was read without modifying its rules.
- Three point-in-time CPU samples showed Google Drive near 99% of one logical CPU, Hammerspoon and MacExplorer near 0%. No thermal warning or swap use was reported during the inspection. This is not proof of the cause of earlier pointer stalls. Google Drive was not stopped or reconfigured, because active synchronization has not been ruled out.

## Remaining
- Battery dimming: automatic brightness adjustment was already off, low-power mode was off, and battery lessbright=1. Noninteractive pmset change was rejected (administrator authentication required). The targeted System Settings checkbox changed from 1 to 0 and was saved, but returned to 1 on reopening; pmset continued to report lessbright=1. Use normal owner-authenticated administration to change it, then verify by readback. No authentication bypass or continuous brightness-forcing loop.
- Current machine is the MacBook Pro, not the Air. No Air settings have been changed.
- MCP worked for several calls but one read returned Unknown session; connection continuity remains unproven.
- Physical hotplug/reboot and end-to-end tests on the Air remain pending.
- No main merge, extra model spend, new software or broad permission grants.
