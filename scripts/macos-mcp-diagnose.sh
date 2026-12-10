#!/bin/bash
# Read-only diagnostic for the existing owner-operated MCP service.
set -euo pipefail
[[ "$(uname -s)" == Darwin ]] || { echo "Requires macOS"; exit 1; }
client=/opt/homebrew/bin/tunnel-client
plist="$HOME/Library/LaunchAgents/com.dvir.local-terminal.plist"
[[ -x "$client" && -f "$plist" ]] || { echo "Existing client or service missing"; exit 1; }
id="$(/usr/libexec/PlistBuddy -c 'Print :ProgramArguments:2' "$plist")"
[[ "$id" =~ ^tunnel_[a-zA-Z0-9]+$ ]] || { echo "Unexpected tunnel ID"; exit 1; }
echo "Tunnel: $id"
launchctl print "gui/$(id -u)/com.dvir.local-terminal" | grep -E 'state =|pid =|runs =|last exit code' || true
"$client" --version
(
  # Use the same runtime credential as the existing login service.
  unset OPENAI_ADMIN_KEY OPENAI_API_KEY
  export CONTROL_PLANE_BASE_URL=https://api.openai.com
  export CONTROL_PLANE_TUNNEL_ID="$id"
  CONTROL_PLANE_API_KEY="$(security find-generic-password -a "$(id -un)" -s com.dvir.local-terminal.control-plane -w)"
  [[ -n "$CONTROL_PLANE_API_KEY" ]] || { echo "Keychain key missing"; exit 1; }
  export CONTROL_PLANE_API_KEY
  echo "Keychain credential present (not printed)"
  if ! "$client" admin tunnels get --help >/dev/null 2>&1; then
    echo "Installed client lacks metadata diagnostic; check CLI help and official release."
    exit 2
  fi
  # Capture output in memory only; never echo raw errors, metadata or credentials.
  if result="$("$client" admin tunnels get "$id" 2>&1)"; then
    echo "Runtime metadata probe: SUCCESS"
  elif [[ "$result" == *401* ]]; then
    echo "Runtime metadata probe: HTTP 401; check runtime key and organization"
  elif [[ "$result" == *403* ]]; then
    echo "Runtime metadata probe: HTTP 403; check organization permissions"
  elif [[ "$result" == *404* ]]; then
    echo "Runtime metadata probe: HTTP 404; check tunnel identity/association"
  else
    echo "Runtime metadata probe: FAILED (unclassified); inspect CLI help locally"
  fi
)
