#!/bin/sh
# Build pinned dependencies; fixed manifest, backup, health and browser gates.
set -eu
cd "$(dirname "$0")"
npm ci --ignore-scripts --no-audit --no-fund
npm run build
exec /usr/bin/python3 ../planning/release.py apply
