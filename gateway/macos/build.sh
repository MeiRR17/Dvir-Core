#!/bin/bash
# Build a self-contained source bundle, ad-hoc signed; no installation or service changes.
set -euo pipefail
umask 077
[[ "$(uname -s)" == Darwin ]] || { echo "macOS required" >&2; exit 1; }
[[ $# == 1 && "$1" == /* && "$1" == *.app ]] || { echo "Usage: bash build.sh /absolute/path/DvirWorkflow.app" >&2; exit 2; }
out="$1"
[[ ! -e "$out" && ! -L "$out" ]] || { echo "Refusing to overwrite existing application" >&2; exit 1; }
parent="$(dirname "$out")"
[[ -d "$parent" ]] || { echo "Output parent must exist" >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
stage="$(mktemp -d "$parent/.dvir-build.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
bundle="$stage/DvirWorkflow.app"
mkdir -p "$bundle/Contents/MacOS"
cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Dvir Workflow</string>
<key>CFBundleDisplayName</key><string>Dvir Workflow</string>
<key>CFBundleIdentifier</key><string>local.dvir.workflow.candidate</string>
<key>CFBundleExecutable</key><string>DvirWorkflow</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
# Bundle reviewed first-party gateway sources, not checkout state, ledgers or secrets.
resources="$bundle/Contents/Resources/gateway"
mkdir -p "$resources"
for source in "$here"/../*.py; do
    [[ -f "$source" && ! -L "$source" ]] || { echo "Unsafe gateway source" >&2; exit 1; }
    case "$(basename "$source")" in test_*) continue ;; esac
    /bin/cp "$source" "$resources/"
done
test -f "$resources/workflow_lifecycle.py"
test -f "$resources/dashboard.py"
test -f "$resources/runtime.py"
/usr/bin/plutil -lint "$bundle/Contents/Info.plist"
/usr/bin/xcrun swiftc -swift-version 5 -framework AppKit -framework WebKit "$here/DvirWorkflow.swift" -o "$bundle/Contents/MacOS/DvirWorkflow"
/usr/bin/codesign --force --sign - "$bundle"
/usr/bin/codesign --verify --strict "$bundle"
[[ ! -e "$out" && ! -L "$out" ]] || { echo "Output appeared during build" >&2; exit 1; }
/bin/mv -n "$bundle" "$out"
[[ ! -e "$bundle" ]] || { echo "Output collision" >&2; exit 1; }
printf 'Built local candidate: %s\n' "$out"
