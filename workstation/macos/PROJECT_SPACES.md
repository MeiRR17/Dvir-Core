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
