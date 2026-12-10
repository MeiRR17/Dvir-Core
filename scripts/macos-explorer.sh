#!/bin/bash
# Dvir-Core: Windows-style macOS file management. No modifier remapping.
set -euo pipefail
mode="${1:---check}"
app="$HOME/Applications/MacExplorer.app"
base="$HOME/.config/dvir-core/backups"
url="https://gitlab.com/freeware2/macexplorer/-/releases/permalink/latest/downloads"
[[ "$(uname -s)" == Darwin ]] || { echo "Requires macOS"; exit 1; }
[[ "$EUID" != 0 ]] || { echo "Run as the signed-in user, not root"; exit 1; }
case "$mode" in --check|--install|--adopt|--finder|--launch) ;; *) echo "Usage: bash macos-explorer.sh [--check|--install|--adopt|--finder|--launch]"; exit 2;; esac
echo "macOS $(sw_vers -productVersion) / $(uname -m)"
if [[ -d /Applications/MacExplorer.app ]]; then app=/Applications/MacExplorer.app; fi
case "$mode" in
--check)
  [[ -d "$app" ]] && echo "Installed: $app" || echo "MacExplorer not installed"
  for k in ShowPathbar ShowStatusBar FXPreferredViewStyle _FXSortFoldersFirst FXDefaultSearchScope AppleShowAllFiles; do
    printf '%s: ' "$k"; defaults read com.apple.finder "$k" 2>/dev/null || echo "(unset)"
  done
  printf 'AppleShowAllExtensions: '; defaults read NSGlobalDomain AppleShowAllExtensions 2>/dev/null || echo "(unset)"
  [[ ! -f "$HOME/.config/karabiner/karabiner.json" ]] || echo "Karabiner config exists; left unchanged."
  ;;
--install|--adopt)
  major="$(sw_vers -productVersion | cut -d. -f1)"
  [[ "$major" -ge 15 ]] || { echo "MacExplorer requires macOS 15+"; exit 1; }
  [[ ! -e "$app" ]] || { echo "Already installed; no overwrite: $app"; exit 0; }
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  if [[ "$mode" == --adopt ]]; then
    archive="${2:-$HOME/Downloads/MacExplorer.zip}"
    [[ -f "$archive" ]] || { echo "Archive not found: $archive"; exit 1; }
    cp "$archive" "$tmp/MacExplorer.zip"
  else
    curl --fail --location --proto '=https' --proto-redir '=https' --retry 2 -o "$tmp/MacExplorer.zip" "$url/MacExplorer.zip"
  fi
  curl --fail --location --proto '=https' --proto-redir '=https' --retry 2 -o "$tmp/sha256" "$url/MacExplorer.zip.sha256"
  expected="$(awk 'NR==1 {print $1}' "$tmp/sha256" | tr '[:upper:]' '[:lower:]')"
  [[ "$expected" =~ ^[0-9a-f]{64}$ ]] || { echo "Unexpected checksum format"; exit 1; }
  actual="$(shasum -a 256 "$tmp/MacExplorer.zip" | awk '{print $1}')"
  [[ "$actual" == "$expected" ]] || { echo "Checksum mismatch; no install"; exit 1; }
  mkdir "$tmp/extracted"
  ditto -x -k "$tmp/MacExplorer.zip" "$tmp/extracted"
  src="$tmp/extracted/MacExplorer.app"
  [[ -d "$src" && -f "$src/Contents/Info.plist" && ! -L "$src" ]] || { echo "Unexpected archive layout"; exit 1; }
  /usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$src/Contents/Info.plist"
  /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$src/Contents/Info.plist"
  echo "Signature / Gatekeeper assessment (informational):"
  codesign --verify --deep --strict "$src" || echo "Signature verification did not pass."
  spctl --assess --type execute --verbose "$src" || echo "Gatekeeper did not accept the bundle; owner review required."
  # Ensure downloads copied by curl cannot silently bypass first-launch review.
  xattr -w com.apple.quarantine "0081;$(printf '%x' "$(date +%s)");DvirCore;" "$src"
  mkdir -p "$HOME/Applications"
  [[ ! -e "$app" ]] || { echo "Destination already exists"; exit 1; }
  ditto "$src" "$app"
  echo "Installed $app (SHA256 $actual). Review provenance and approve first launch only if trusted."
  ;;
--finder)
  backup="$base/$(date +%Y%m%d-%H%M%S)-$$"; mkdir -p "$backup"; chmod 700 "$backup"
  # Snapshot individual preferences for precise rollback, not the whole domain.
  restore="$backup/restore.sh"
  printf '#!/bin/bash\nset -e\n' > "$restore"
  setpref() {
    local domain="$1" key="$2" kind="$3" value="$4" old
    if old="$(defaults read "$domain" "$key" 2>/dev/null)"; then
      if [[ "$kind" == -bool && "$old" != 0 && "$old" != 1 ]]; then echo "Unexpected boolean: $key"; return 1; fi
      printf 'defaults write %q %q %q %q\n' "$domain" "$key" "$kind" "$old" >> "$restore"
    else
      printf 'defaults delete %q %q 2>/dev/null || true\n' "$domain" "$key" >> "$restore"
    fi
  }
  setpref com.apple.finder ShowPathbar -bool true
  setpref com.apple.finder ShowStatusBar -bool true
  setpref com.apple.finder FXPreferredViewStyle -string Nlsv
  setpref NSGlobalDomain AppleShowAllExtensions -bool true
  setpref com.apple.finder _FXSortFoldersFirst -bool true
  setpref com.apple.finder FXDefaultSearchScope -string SCcf
  setpref com.apple.finder AppleShowAllFiles -bool true
  chmod 700 "$restore"
  echo "Rollback: bash $restore"
  defaults write com.apple.finder ShowPathbar -bool true
  defaults write com.apple.finder ShowStatusBar -bool true
  defaults write com.apple.finder FXPreferredViewStyle -string Nlsv
  defaults write NSGlobalDomain AppleShowAllExtensions -bool true
  defaults write com.apple.finder _FXSortFoldersFirst -bool true
  defaults write com.apple.finder FXDefaultSearchScope -string SCcf
  defaults write com.apple.finder AppleShowAllFiles -bool true
  echo "Preferences written. Relaunch Finder manually once file transfers finish. Karabiner unchanged."
  ;;
--launch)
  [[ -d "$app" ]] || { echo "Install MacExplorer first"; exit 1; }
  open "$app"
  ;;
esac
