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

## Standing owner authorization — MacBook Pro
- On 2026-12-10 the owner explicitly granted standing broad authorization for ChatGPT to perform work on this MacBook Pro, including local diagnostics, software installation, configuration, development, and testing within the requested workflows, without repeatedly requesting routine approval.
- Authorization is not a technical grant: use the authenticated MCP connection and its actual permitted scopes; respect macOS security controls, existing server allowlists, and any required confirmations. Do not expose credentials, disable security protections, or infer permission for unrelated devices, third-party accounts, destructive operations, or spending.
- Keep the owner-controlled LaunchAgent available without an open Terminal window. Preserve its stop controls and existing keyboard mappings. Do not claim execution or successful connection until verified.
- Current blocker: the installed LaunchAgent runs, but the remote connection has returned Session terminated; prior logs report HTTP 401. The owner reports updating API key permissions and restarting the service; end-to-end access remains unverified.

## Verified workstation state — 2026-12-10

This supersedes the earlier blocked status. The original tunnel recovered after a manual launch with a different valid runtime key. An actual remote command returned macOS 15.7.7 / arm64 and exit code 0. The locally installed MacExplorer 1.3.17 was adopted from Downloads, checksum checked, and Gatekeeper reported accepted / Notarized Developer ID for this particular build. Do not generalize notarization to future builds.

- MacExplorer is installed at ~/Applications/MacExplorer.app, bundle ID com.freeware2.macexplorer. Signature verified. Keyboard mode is windows.
- Dock: first persistent application; Finder remains the system-pinned item. The user requests replacement and Finder-style icon, but the standard icon API failed under the current permissions. No SIP or signed bundle changes. Native Open/Save panels remain system-owned.
- Karabiner: Win+E opens MacExplorer; Alt+Left/Right use history, Alt+Up parent, Ctrl+Y redo, Alt+F4 close window. Existing keyboard profile and exceptions preserved. Configuration linted and read back; not all physical keys individually tested.
- GUI history Back and Forward verified using actual menu actions. Physical mouse buttons not verified. MX Master 3S capture and its app-specific mouse rules were removed from Karabiner to isolate intermittent pointer freezing; Logitech remains responsible for the mouse. Do not re-enable capture without testing. Google Drive and Finder exhibited high CPU during diagnosis; no causal conclusion.
- Finder fallback settings were applied and read back. Backups of Finder, Dock and Karabiner exist under the user's configuration directories. No full reboot acceptance test yet.

## MCP login handoff and recovery

Original tunnel ID: tunnel_6b060700ce0c8191a16f94e40d7c122b. Keep the existing plugin and server. The replacement tunnel is not needed. The old Keychain credential was rejected; the working foreground credential has not yet been transferred. No API key is stored in GitHub, the plist or this document.

LaunchAgent: ~/Library/LaunchAgents/com.dvir.local-terminal.plist; runner: ~/.local/share/dvir-local-terminal/run-login-service.sh; logs: ~/Library/Logs/DvirLocalTerminal/stderr.log. RunAtLoad and KeepAlive are true; the original tunnel ID and plist validity were verified. The agent was unloaded while the foreground connection was working.

Run scripts/macos-mcp-handoff.sh in a separate interactive Terminal window and enter the same known-good runtime key in the local hidden Keychain prompt. It validates the original tunnel and exactly one foreground client, saves the credential, stops the foreground process, loads the service, and checks fresh metadata. If authentication fails, restore the known-good manual invocation:

```bash
bash
export CONTROL_PLANE_TUNNEL_ID=tunnel_6b060700ce0c8191a16f94e40d7c122b
printf 'Paste working API key: '
read -rs CONTROL_PLANE_API_KEY
printf '\n'
export CONTROL_PLANE_API_KEY
exec /opt/homebrew/bin/tunnel-client run \
  --mcp.command "command=$HOME/.local/share/dvir-local-terminal/start-server.sh" \
  --mcp.oauth-discovery disabled \
  --mcp.stdio-send-initialized-notification \
  --mcp.max-concurrent-requests 8 \
  --health.listen-addr 127.0.0.1:0
```

Do not print or inspect credentials. The Homebrew process executable is under Cellar/tunnel-client/.../libexec/tunnel-client; pgrep -x tunnel-client missed the running process on this machine, so use ps PID/UID/comm only. Metadata fetched is evidence of authentication, not end-to-end service readiness. Acceptance: fresh successful remote command, close the original Terminal, fresh remote command, then an owner-controlled login/reboot and another remote command. A user LaunchAgent starts after login, not before login or while the Mac is off. No Tailscale. No extra API model calls are necessary for these checks.

Naming preference: reserve Dvir branding for core projects (e.g. DvirOS, Dvir-Core); use functional names for supporting tools. Preserve existing service identifiers for compatibility.

## Credential truncation diagnosis and corrected handoff — 2026-12-10

A second foreground connection was verified end-to-end after the earlier handoff failed. The saved Keychain credential independently failed the official read-only tunnel metadata lookup with HTTP 401; the stored length was exactly 128 characters. Apple documents the getpass() limit of 128 characters, consistent with the failure of the old `security add-generic-password ... -w` interactive prompt. A synthetic non-secret 240-character roundtrip through `security -q -i` on this Mac passed. No active runtime credential was extracted from another process.

Use the revised handoff helper, which invokes repair-login-credential.py in an owner-controlled Terminal. The full input is first authenticated against the original tunnel metadata endpoint. The helper supplies the value to security's local stdin (not process arguments), checks exact readback and repeats authentication. Only after all three checks pass does the handoff stop the foreground connection. On background verification failure the helper restores foreground mode with the prevalidated credential if the background service can be stopped. Do not use the old bare -w prompt or put a secret into a command line, repository, log or chat. Authentication and actual remote MCP use after handoff and login still require verification; neither is claimed here.

## Background service acceptance — 2026-12-10

The corrected credential repair and owner-operated handoff passed all four checks: input authentication, exact Keychain roundtrip, saved credential authentication and background metadata authentication. The LaunchAgent was running (PID 73053 at verification), enabled, with RunAtLoad and KeepAlive true. A fresh remote MCP command returned REMOTE_MCP_OK, macOS 15.7.7, and successful completion. The tunnel-client process had parent PID 1 and no controlling TTY; it no longer depends on the foreground Terminal session.

The background service can execute local shell commands and read the frontmost application name. Accessibility is a separate unresolved permission: AXIsProcessTrusted() returned false in a background child, and a read-only System Events menu query returned osascript is not allowed assistive access (-1719). The Terminal's existing Accessibility authorization does not automatically extend to this launch context. Do not bypass TCC, grant broad permissions automatically, or claim GUI control is verified. Use explicit owner-approved macOS permissions or an already authorized GUI integration as appropriate.

Actual post-reboot / post-login verification is pending; do not claim it passed until a fresh MCP command succeeds after an owner-initiated reboot. No secret has been included in this documentation.

## Terminal-independent connection and GUI permission acceptance — 2026-12-10

The owner quit Terminal. A fresh MCP command returned MCP_AFTER_TERMINAL_QUIT_OK, Terminal process not-running, LaunchAgent running PID 73053, parent PID 1 and no controlling TTY. The owner then explicitly enabled Accessibility for tunnel-client in macOS System Settings. A fresh remote check returned AXIsProcessTrusted() = true and a read-only System Events query returned Finder menu names with exit code 0. This supersedes the prior Accessibility permission gap. Basic GUI access is verified; comprehensive GUI operation tests and actual reboot/login acceptance remain pending. Do not claim a reboot was tested. No secrets recorded.

## MacExplorer side-button acceptance — 2026-12-10

Logi Options+ initially assigned MX Master 3S side buttons to macOS navigation gestures, which did not reach Hammerspoon as raw mouse events. A MacExplorer-specific Logitech profile was created through the supported UI and read back from settings.db: rear button F18, front button F19. Global and Chrome mappings remain unchanged. The Hammerspoon module scripts/macos/macexplorer_integration.lua uses application-scoped hotkeys and native Go > Back / Forward menu actions, with no raw mouse interception. Karabiner continues to ignore the pointing device. The owner reported that both buttons work; subsequent runtime diagnostics confirmed three Back and three Forward actions, zero failures and zero blocked events. MacExplorer's original code signature passed deep strict verification. Local backups exist under ~/.hammerspoon/backups/. The Logitech profile itself remains on the Mac; no complete Logitech database or account data was exported. Finder-style icon, native Open/Save integration and actual reboot verification are still pending.

## Native file-panel bridge and icon status — 2026-12-10

Installed scripts/macos/macexplorer_dialog_bridge.lua in ~/.hammerspoon and registered it in init.lua without altering the existing project-spaces, mission-label or mouse integration modules. Physical Alt+Shift+G explicitly copies the current local MacExplorer folder path using the window AXDocument file URL; the shortcut is restricted by context to MacExplorer or a native Open/Save panel. In the panel, use physical Ctrl+Shift+G (logical Cmd+Shift+G), Ctrl+V, then Enter to navigate to the copied directory. No automatic open/save, sandbox bypass, arbitrary app content traversal or keyboard logging is implemented. Native temporary test panels returned open-panel/true and save-panel/true, and normal Explorer/browser windows were rejected. Folder resolution and module loading were verified; owner end-to-end keyboard interaction is pending. The bridge is a clipboard-assisted integration, not a replacement for native file panels.

Finder-style icon remains unapplied: attempts using the native Get Info image field could not retain target focus, and no custom icon metadata was saved. Original application bundle, code signature and Gatekeeper acceptance remain intact. Do not edit signed Contents or disable SIP/TCC to change the icon. The native user-operated Get Info icon paste remains the safe next option. Reboot acceptance remains pending.

