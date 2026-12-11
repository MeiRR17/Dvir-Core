#!/bin/bash
# Explicit owner launch from a freshly extracted, reviewed source package.
set -euo pipefail
umask 077
[[ "$(uname -s)" == Darwin ]] || { echo "This launcher requires macOS." >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
gateway="$(cd "$here/.." && pwd)"
[[ -f "$gateway/workflow_lifecycle.py" && -f "$gateway/dashboard.py" ]] || { echo "Extract the complete source package first." >&2; exit 1; }
python_bin=""
for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$HOME/.local/share/dvir-local-terminal/venv311/bin/python" /usr/bin/python3; do
  if [[ -x "$candidate" ]] && "$candidate" -I -B -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'; then
    python_bin="$candidate"
    break
  fi
done
[[ -n "$python_bin" ]] || { echo "Python 3.11 or later is required. No software was installed." >&2; exit 1; }
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
echo "Checking local gateway..."
"$python_bin" -B -s "$gateway/commissioning_preflight.py"
echo "This uses the existing private runtime. It will not stop an existing server or launch an agent."
read -r -p "Start or reuse the local gateway and open the browser? [y/N] " answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0
"$python_bin" -B -s "$gateway/workflow_lifecycle.py" start
"$python_bin" -B -s "$gateway/workflow_lifecycle.py" health
echo "If an existing gateway was already running, its version has not been changed."
/usr/bin/open 'http://127.0.0.1:18766/'
