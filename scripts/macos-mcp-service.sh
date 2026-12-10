#!/bin/bash
# Owner-operated login service for the existing Dvir Local Terminal MCP.
# No sudo, new tunnel, public listener, or change to server authorization.
set -euo pipefail
umask 077
[[ "$(uname -s)" == Darwin && "$EUID" != 0 ]] || { echo "Run on macOS as the signed-in owner (no sudo)."; exit 1; }
label="com.dvir.local-terminal"
root="$HOME/.local/share/dvir-local-terminal"
agent="$HOME/Library/LaunchAgents/$label.plist"
logs="$HOME/Library/Logs/DvirLocalTerminal"
domain="gui/$(id -u)"
account="$(id -un)"
service="com.dvir.local-terminal.control-plane"
client="/opt/homebrew/bin/tunnel-client"
case "${1:-status}" in
install)
  tunnel_id="${2:-}"
  [[ "$tunnel_id" =~ ^tunnel_[a-zA-Z0-9]+$ ]] || { echo "Usage: $0 install EXISTING_TUNNEL_ID"; exit 2; }
  [[ -x "$client" && -x "$root/start-server.sh" ]] || { echo "Existing tunnel client or server launcher missing; no changes."; exit 1; }
  [[ ! -e "$agent" ]] || { echo "Service already installed; use status or start. No overwrite."; exit 1; }
  if pgrep -x tunnel-client >/dev/null; then echo "A tunnel-client is already running. Stop the old foreground process first; no changes."; exit 1; fi
  [[ ! -e "$root/run-login-service.sh" ]] || { echo "Existing service launcher found; inspect before replacing."; exit 1; }
  mkdir -p "$HOME/Library/LaunchAgents" "$logs"
  chmod 700 "$logs"
  echo "Enter the existing tunnel API key in the local Keychain prompt. Never send it in chat."
  /usr/bin/security add-generic-password -U -a "$account" -s "$service" -w
  cat > "$root/run-login-service.sh" <<'RUNNER'
#!/bin/bash
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
root="$HOME/.local/share/dvir-local-terminal"
export CONTROL_PLANE_TUNNEL_ID="${1:?Missing tunnel id}"
CONTROL_PLANE_API_KEY="$(/usr/bin/security find-generic-password -a "$(id -un)" -s com.dvir.local-terminal.control-plane -w)"
[[ -n "$CONTROL_PLANE_API_KEY" ]] || { echo "Keychain credential unavailable" >&2; exit 1; }
export CONTROL_PLANE_API_KEY
exec /opt/homebrew/bin/tunnel-client run \
  --mcp.command "command=$root/start-server.sh" \
  --mcp.oauth-discovery disabled \
  --mcp.stdio-send-initialized-notification \
  --mcp.max-concurrent-requests 8 \
  --health.listen-addr 127.0.0.1:0
RUNNER
  chmod 700 "$root/run-login-service.sh"
  # PlistBuddy handles quoting and XML escaping; no API key in the plist.
  /usr/libexec/PlistBuddy -c "Add :Label string $label" "$agent"
  /usr/libexec/PlistBuddy -c "Add :ProgramArguments array" "$agent"
  /usr/libexec/PlistBuddy -c "Add :ProgramArguments:0 string /bin/bash" "$agent"
  /usr/libexec/PlistBuddy -c "Add :ProgramArguments:1 string '$root/run-login-service.sh'" "$agent"
  /usr/libexec/PlistBuddy -c "Add :ProgramArguments:2 string $tunnel_id" "$agent"
  /usr/libexec/PlistBuddy -c "Add :RunAtLoad bool true" "$agent"
  /usr/libexec/PlistBuddy -c "Add :KeepAlive bool true" "$agent"
  /usr/libexec/PlistBuddy -c "Add :ThrottleInterval integer 30" "$agent"
  /usr/libexec/PlistBuddy -c "Add :StandardOutPath string '$logs/stdout.log'" "$agent"
  /usr/libexec/PlistBuddy -c "Add :StandardErrorPath string '$logs/stderr.log'" "$agent"
  chmod 600 "$agent"
  /usr/bin/plutil -lint "$agent"
  launchctl enable "$domain/$label"
  launchctl bootstrap "$domain" "$agent"
  echo "Service registered. Local running status is not proof of remote MCP readiness."
  launchctl print "$domain/$label"
  ;;
status)
  launchctl print "$domain/$label"
  ;;
stop)
  launchctl disable "$domain/$label"
  if launchctl print "$domain/$label" >/dev/null 2>&1; then launchctl bootout "$domain/$label"; fi
  echo "Service disabled, including after next login."
  ;;
start)
  [[ -f "$agent" ]] || { echo "Install the service first."; exit 1; }
  launchctl enable "$domain/$label"
  if launchctl print "$domain/$label" >/dev/null 2>&1; then
    launchctl kickstart "$domain/$label"
  else
    launchctl bootstrap "$domain" "$agent"
  fi
  ;;
*) echo "Usage: $0 {install EXISTING_TUNNEL_ID|status|stop|start}"; exit 2;;
esac
