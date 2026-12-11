#!/bin/bash
# Build a reviewed Dvir Workflow candidate in a fresh checkout. No existing checkout,
# application, gateway service, private runtime or shell settings are changed.
set -euo pipefail
umask 077
if [[ $# != 3 || "$1" != "--reviewed-sha" || ! "$2" =~ ^[0-9a-f]{40}$ || "$3" != /* || "$3" != *.app ]]; then
  echo 'Usage: bash build-reviewed.sh --reviewed-sha FULL_SHA /absolute/new/DvirWorkflow.app' >&2
  exit 2
fi
[[ "$(uname -s)" == Darwin ]] || { echo "macOS required" >&2; exit 1; }
sha="$2"
out="$3"
[[ ! -e "$out" && ! -L "$out" && -d "$(dirname "$out")" ]] || { echo "Choose an unused output with an existing parent" >&2; exit 1; }
branch=feature/agent-gateway-subscription-only
base="$(mktemp -d /tmp/dvir-native-build.XXXXXXXX)"
trap 'rm -rf -- "$base"' EXIT
mkdir -m 700 "$base/home"
repo="$base/checkout"
git_clean() {
  env -i HOME="$base/home" PATH=/usr/bin:/bin TMPDIR="$base" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 /usr/bin/git "$@"
}
git_clean -c core.hooksPath=/dev/null clone --no-checkout --single-branch --branch "$branch" https://github.com/MeiRR17/Dvir-Core.git "$repo" >&2
git_clean -C "$repo" merge-base --is-ancestor "$sha" "refs/remotes/origin/$branch"
git_clean -C "$repo" -c core.hooksPath=/dev/null checkout --detach "$sha" >&2
[[ "$(git_clean -C "$repo" rev-parse HEAD)" == "$sha" ]]
python_bin="$(command -v python3)" || { echo "Python 3.11+ required" >&2; exit 1; }
"$python_bin" -I -B -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'
# A temporary HOME is not a sandbox. Only execute a SHA you have explicitly reviewed.
env -i HOME="$base/home" PATH=/usr/bin:/bin TMPDIR="$base" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 "$python_bin" -B -s "$repo/gateway/commissioning_smoke.py"
# Preserve regular Apple developer-tool discovery for the actual build.
/bin/bash "$repo/gateway/macos/build.sh" "$out"
/usr/bin/codesign --verify --strict "$out"
printf 'Reviewed source revision: %s\nCandidate: %s\nNo app was launched or service started.\n' "$sha" "$out"
