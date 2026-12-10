#!/bin/bash
# Interactive owner operation. Validate credentials before touching the live tunnel.
set -euo pipefail
umask 077
label=com.dvir.local-terminal
domain="gui/$(id -u)"
root="$HOME/.local/share/dvir-local-terminal"
agent="$HOME/Library/LaunchAgents/$label.plist"
log="$HOME/Library/Logs/DvirLocalTerminal/stderr.log"
[[ -t 0 && -t 1 && "$(uname -s)" == Darwin && "$EUID" != 0 ]] || { echo "Use your own interactive macOS Terminal, without sudo."; exit 1; }
[[ -f "$agent" && -x "$root/run-login-service.sh" ]] || { echo "Service files missing; stop."; exit 1; }
plutil -lint "$agent" >/dev/null
if launchctl print "$domain/$label" >/dev/null 2>&1; then
  echo "LaunchAgent already loaded; no changes."; exit 1
fi
tunnel=$(/usr/libexec/PlistBuddy -c 'Print :ProgramArguments:2' "$agent")
[[ "$tunnel" == tunnel_6b060700ce0c8191a16f94e40d7c122b ]] || { echo "Unexpected tunnel; stop."; exit 1; }
pids=$(ps -axo uid=,pid=,comm= | awk -v uid="$(id -u)" '$1 == uid && $3 ~ /\/tunnel-client$/ {print $2}')
[[ "$pids" =~ ^[0-9]+$ ]] || { echo "Expected one foreground tunnel client; no changes."; exit 1; }
pid="$pids"
/usr/bin/python3 "$root/repair-login-credential.py"
echo "Verified full-length credential. Switching to background service."
current=$(ps -p "$pid" -o uid=,comm= | awk -v uid="$(id -u)" '$1 == uid && $2 ~ /\/tunnel-client$/ {print "ok"}')
[[ "$current" == ok ]] || { echo "Foreground process changed; stop."; exit 1; }
mkdir -p "$(dirname "$log")"
touch "$log"
offset=$(wc -c < "$log" | tr -d ' ')
kill -TERM "$pid"
for i in {1..20}; do
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 0.5
done
if kill -0 "$pid" 2>/dev/null; then echo "Old client has not stopped; no second client launched."; exit 1; fi
fallback() {
  echo "Background verification failed. Restoring foreground with the validated Keychain credential."
  launchctl bootout "$domain/$label" 2>/dev/null || true
  if launchctl print "$domain/$label" >/dev/null 2>&1; then echo "Service still loaded; stop before starting a second client."; exit 1; fi
  exec /bin/bash "$root/run-login-service.sh" "$tunnel"
}
launchctl enable "$domain/$label" || fallback
launchctl bootstrap "$domain" "$agent" || fallback
for i in {1..30}; do
  fresh=$(tail -c "+$((offset+1))" "$log")
  if printf '%s\n' "$fresh" | grep -qE 'invalid_api_key|401 Unauthorized'; then fallback; fi
  if printf '%s\n' "$fresh" | grep -q 'tunnel metadata fetched'; then
    echo "BACKGROUND AUTHENTICATION: PASS"
    launchctl print "$domain/$label" | grep -E 'state =|pid =' || true
    echo "Ready for a fresh remote MCP check. No reboot yet."
    exit 0
  fi
  sleep 1
done
fallback
