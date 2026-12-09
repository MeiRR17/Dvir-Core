#!/bin/sh
# Build pinned dependencies; fixed manifest, backup, health and browser gates.
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 ../planning/validate.py
/usr/bin/python3 ../planning/evidence.py
/usr/bin/python3 ../planning/shared_parity.py
npm ci --ignore-scripts --no-audit --no-fund
npm run build
exec /usr/bin/python3 ../planning/release.py apply
