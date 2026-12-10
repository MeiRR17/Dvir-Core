# Project-based macOS Spaces
2026-12-10. Owner requested independent arrangement on each native desktop, custom project names and keyboard-only left/right switching.

## Status
Prototype stored in project_spaces.lua. Not activated or tested on the physical Mac: local terminal twice returned Session terminated before even a read-only command. No live settings changed.

## Deployment gates
1. Verify target Mac hostname, macOS and Hammerspoon version (module uses 1.x Lua API), Accessibility permissions, current window manager and external keyboard mappings. Back up existing Hammerspoon init.lua and settings. Do not overwrite it or run two auto-tilers.
2. System Settings > Desktop & Dock > Mission Control: disable Automatically rearrange Spaces based on most recent use. Consider disabling When switching to an application, switch to a Space with open windows for the application if owner wants isolation. Do not change separate displays setting without confirmation.
3. Keyboard > Keyboard Shortcuts > Mission Control: enable Move left a space / Move right a space. Owner prefers Windows-like physical Ctrl+Win+Left/Right; capture those physical chords in the UI, verify conflicts first. With the reported swap, logical Control is typically physical Win/Command; native default logical Control+Arrow may already work with physical Win+Arrow. Preserve all remapping exceptions.
4. Copy project_spaces.lua to ~/.hammerspoon/dvir_project_spaces.lua. Add to existing init.lua without replacing any existing content: local projectSpaces = require("dvir_project_spaces"); projectSpaces.start({autoTile=false}). Reload only after inspecting config and confirming no collisions. Rename via the new menu bar item; toggle automatic arrangement only after excluding/stopping competing tiler.
5. Test with two native desktop Spaces and disposable windows. Move a window using Mission Control; destination should reflow after membership stabilizes; source reflows when next visible (Hammerspoon cannot reliably enumerate hidden Spaces). Test opening/closing, no reflow when unchanged, no cross-Space mixing, fullscreen/sticky exclusion, screen geometry on external display, names persistence, keyboard shortcuts. Check app minimum sizes and groups over six windows (prototype leaves those unchanged).
6. Rollback: module.stop() or remove only the new loader line and reload; restore settings individually if necessary. No SIP changes, no Tailscale.

## Limits
Names are menu bar aliases keyed by native Space ID; Apple's Mission Control still says Desktop N. IDs may change when desktops are recreated or across sessions, so verify persistence. This prototype does not provide true background reflow of invisible Spaces, per-project app launch rules, or integration with the existing dashboard. No changes to modifier mapping. Keyboard shortcuts use native OS configuration, not this module. Before promotion, integrate with existing manager rather than install a competing tiler.

References: https://www.hammerspoon.org/docs/hs.spaces.html ; https://www.hammerspoon.org/docs/hs.window.html ; https://support.apple.com/guide/mac-help/mh14112/mac

## Deployment evidence — 2026-12-10 18:24 Israel time
- Local terminal restored; target confirmed Mys-MacBook-Pro.local, macOS 15.7.7, Hammerspoon 1.1.1. Two displays and five native user Spaces observed.
- Installed module and minimal new init.lua (no existing init.lua), launched Hammerspoon with autoTile=false and legacyReleased=false. Lua syntax check passed; after reload IPC status confirmed running=true, menu=true, accessibility=false, autoTile=false, legacyReleased=false. Local Git blob hash matched d15079a50508a07f884da7cea465aa848981f26c. No names assigned by assistant.
- Karabiner selected profile backed up, added two exact Control+Command+Arrow mappings to native Control+Arrow (left/right) with existing remote-desktop exclusions, preserving other rules. JSON readback confirmed; physical keyboard test pending. Dock mru-spaces preference backed up and set false; readback 0; live behavior not yet tested. No Dock restart performed.
- Legacy external workspace LaunchAgent was present in initial inspection (15-second tick, Chrome geometry-based membership, remembered hidden windows); final launchctl check unexpectedly returned service not found. This session did not unload it. Reconcile concurrent changes and restore only confirmed legacy-hidden windows before releasing arrangement gate. Do not enable new tiler until user grants Hammerspoon Accessibility and migration is verified.
- Backup directory: ~/.config/dvir-core/backups/project-spaces-20261210-182347. Remaining acceptance: user grant Accessibility, physical Ctrl+Win+Arrow test, legacy reconciliation, test per-Space arrangement, name persistence and startup.
