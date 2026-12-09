#!/bin/sh
# Build pinned dependencies locally; preserve legacy assets and existing service.
set -eu
cd "$(dirname "$0")"
npm ci --ignore-scripts --no-audit --no-fund
npm run build
runtime="$HOME/Library/Application Support/Dvir-Core/dashboard"
test -f "$runtime/server.py"
mkdir -p "$runtime/refine/assets"
cp ../planning/backlog.json "$runtime/roadmap.json"
chmod 600 "$runtime/roadmap.json"
cp dist/assets/* "$runtime/refine/assets/"
cp dist/index.html "$runtime/refine/.index.new"
mv "$runtime/refine/.index.new" "$runtime/refine/index.html"
for f in server.py api_contract.py index.html project_inventory.py resource_history.py resource_incidents.py gateway_status.py plan_overview.py service_actions.py cleanup_review.py; do
  cp "../dashboard/$f" "$runtime/$f"
  chmod 600 "$runtime/$f"
done
/bin/launchctl kickstart -k "gui/$(id -u)/com.dvircore.dashboard"
