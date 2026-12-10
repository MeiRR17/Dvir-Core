#!/bin/bash
# Run interactively in a NEW local Terminal window. Never pass a secret as an argument.
set -euo pipefail
umask 077
label=com.dvir.local-terminal
domain="gui/$(id -u)"
agent="$HOME/Library/LaunchAgents/$label.plist"
log="$HOME/Library/Logs/DvirLocalTerminal/stderr.log"
[[ -t 0 && -t 1 && "$(uname -s)" == Darwin && "$EUID" != 0 ]] || { echo "Run in your own interactive macOS Terminal, without sudo."; exit 1; }
[[ -f "$agent" ]] || { echo "LaunchAgent missing; stop."; exit 1; }
plutil -lint "$agent" >/dev/null
if launchctl print "$domain/$label" >/dev/null 2>&1; then
  echo "LaunchAgent is already loaded. No changes made."; exit 1
fi
tunnel=$(/usr/libexec/PlistBuddy -c 'Print :ProgramArguments:2' "$agent")
[[ "$tunnel" == tunnel_6b060700ce0c8191a16f94e40d7c122b ]] || { echo "Unexpected tunnel; stop."; exit 1; }
pids=$(ps -axo uid=,pid=,comm= | awk -v uid="$(id -u)" '$1 == uid && $3 ~ /\/tunnel-client$/ {print $2}')
[[ "$pids" =~ ^[0-9]+$ ]] || { echo "Expected exactly one foreground tunnel-client. No changes made."; exit 1; }
pid="$pids"
echo "Paste the SAME API key that successfully connected the foreground client today."
echo "The local Keychain prompt hides the key; do not send it in ChatGPT."
/usr/bin/security add-generic-password -U -a "$(id -un)" -s com.dvir.local-terminal.control-plane -w
echo "Keychain updated. Switching the original tunnel to the login service."
current=$(ps -p "$pid" -o uid=,comm= | awk -v uid="$(id -u)" '$1 == uid && $2 ~ /\/tunnel-client$/ {print "ok"}')
[[ "$current" == ok ]] || { echo "Foreground process changed; stop."; exit 1; }
kill -TERM "$pid"
for i in {1..20}; do
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 0.5
done
if kill -0 "$pid" 2>/dev/null; then echo "Foreground client has not stopped; no second client started."; exit 1; fi
mkdir -p "$(dirname "$log")"
touch "$log"
offset=$(wc -c < "$log" | tr -d ' ')
launchctl enable "$domain/$label"
launchctl bootstrap "$domain" "$agent"
for i in {1..15}; do
  fresh=$(tail -c "+$((offset+1))" "$log")
  if printf '%s\n' "$fresh" | grep -q 'tunnel metadata fetched'; then
    echo "Control-plane metadata fetched using the background service."
    launchctl print "$domain/$label" | grep -E 'state =|pid ='
    echo "Next: verify a fresh command from ChatGPT. No reboot yet."
    exit 0
  fi
  if printf '%s\n' "$fresh" | grep -qE 'invalid_api_key|401 Unauthorized'; then
    launchctl bootout "$domain/$label" || true
    echo "Authentication failed; background service stopped. Restore the known-good foreground session."
    exit 1
  fi
  sleep 1
done
echo "Service loaded, but fresh control-plane authentication has not been verified."
echo "Inspect only the new log entries before making further changes."
exit 2
