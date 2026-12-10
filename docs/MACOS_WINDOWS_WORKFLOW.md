# macOS Windows-style workstation policy

Owner-approved preference, 2026-12-10. Applies to the owner's macOS workstations; verify each keyboard/profile before applying changes.

## Keyboard contract
- The owner reports that the physical Control and Command keys have already been deliberately swapped in a controlled configuration. Preserve that mapping and its existing exceptions; never reset or blindly duplicate it.
- In user-facing instructions label physical keys, not merely macOS logical modifiers. Where the swap applies, physical Ctrl emits logical Command and physical Command emits logical Control. E.g. physical Ctrl+Shift+G opens Go to Folder in standard macOS file dialogs; physical Ctrl+C/V copy/paste. Verify per-device/profile exceptions before making claims.
- Prefer Windows-style Ctrl+L, Ctrl+T, Ctrl+X/C/V, Enter, F2, Alt+Left/Right/Up, and an Explorer launch shortcut. Test MacExplorer's Windows and Mac keyboard modes against the existing swap; avoid double remapping. Any new Karabiner rules must be application-scoped and preserve unrelated shortcuts.

## File manager
- Selected application: https://github.com/macfreeware/macexplorer (GPL-3.0, macOS 15+, native Swift). Do not substitute similarly named apps silently.
- Upstream download: https://gitlab.com/freeware2/macexplorer/-/releases/permalink/latest/downloads/MacExplorer.zip ; companion SHA-256 file: https://gitlab.com/freeware2/macexplorer/-/releases/permalink/latest/downloads/MacExplorer.zip.sha256 .
- Verify checksum, version, and provenance before install. Upstream states app is not notarized; leave Gatekeeper enabled and let owner make an informed decision in macOS Privacy & Security if blocked. Do not automatically remove quarantine or grant Full Disk Access.
- Use MacExplorer as primary interactive file manager: pin to Dock, Windows-style Details view, address bar, folders first, tabs, quick access. Test folder-opening integration if the installed build supports it; do not claim this feature without testing. Finder and native Open/Save dialogs remain available as system fallback; do not remove Finder or disable SIP.
- Keep existing local-first, no-Tailscale policy. Do not use Google Drive as an installation dependency.

## Finder fallback configuration
Run only on the intended Mac, as the signed-in user, after checking for active file transfers and backing up existing settings:
```sh
mkdir -p "$HOME/.config/dvir-core/backups"
defaults export com.apple.finder "$HOME/.config/dvir-core/backups/finder-$(date +%Y%m%d-%H%M%S).plist"
defaults write com.apple.finder ShowPathbar -bool true
defaults write com.apple.finder ShowStatusBar -bool true
defaults write com.apple.finder FXPreferredViewStyle -string Nlsv
defaults write NSGlobalDomain AppleShowAllExtensions -bool true
defaults write com.apple.finder _FXSortFoldersFirst -bool true
defaults write com.apple.finder FXDefaultSearchScope -string SCcf
defaults write com.apple.finder AppleShowAllFiles -bool true
# Restart Finder only after confirming no transfers: killall Finder
```
Use Finder View > Show View Options > Use as Defaults if individual folder views override list view.

## Acceptance and status
- Check actual Mac model/OS and keyboard profile, verify download, launch app, test physical Ctrl+L with pasted local path, Ctrl+C/X/V on disposable files, F2/Enter, navigation, and native Chrome file chooser fallback. Confirm whether system folder dispatch can be changed and reversed; do not force undocumented system defaults.
- 2026-12-10: documentation recorded; local terminal returned Session terminated before executing even a read-only check. Installation, Finder preferences, Dock integration, and key tests are **not verified or applied**.
