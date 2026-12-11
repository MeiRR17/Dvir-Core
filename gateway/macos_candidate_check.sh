#!/bin/bash
# Dvir Workflow: isolated verification of a specific release candidate.
# Does not install or start the live dashboard.
set -euo pipefail
umask 077
sha=cc0cad10ce8b3d4e6e2e1500bcbfbc41223cb691
branch=feature/agent-gateway-subscription-only
if [[ "${1:-}" == '--help' ]]; then
  printf 'Usage: bash %s --reviewed-sha %s [--full-regression]\n' "$0" "$sha"
  printf 'Review the pinned GitHub commit first. Optional full regression uses synthetic fixtures.\n'
  exit 0
fi
if [[ "${1:-}" != '--reviewed-sha' || "${2:-}" != "$sha" || ( $# != 2 && $# != 3 ) || ( $# == 3 && "${3:-}" != '--full-regression' ) ]]; then
  printf 'Review https://github.com/MeiRR17/Dvir-Core/commit/%s first.\n' "$sha" >&2
  printf 'Then run with --reviewed-sha %s\n' "$sha" >&2
  exit 2
fi
if [[ "$(uname -s)" != Darwin ]]; then
  printf 'This acceptance launcher is intended for macOS.\n' >&2; exit 1
fi
python_bin="$(command -v python3)" || { echo 'Python 3.11+ is required.' >&2; exit 1; }
"$python_bin" -I -B -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)' || { echo 'Python 3.11+ is required.' >&2; exit 1; }
base="$(mktemp -d /tmp/dvir-mac-check.XXXXXXXX)"
trap 'rm -rf -- "$base"' EXIT
mkdir -m 700 "$base/home"
repo="$base/checkout"
safe_git() {
  env -i HOME="$base/home" PATH=/usr/bin:/bin TMPDIR="$base" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 /usr/bin/git "$@"
}
safe_git -c core.hooksPath=/dev/null clone --no-checkout --single-branch --branch "$branch" https://github.com/MeiRR17/Dvir-Core.git "$repo" >&2
safe_git -C "$repo" merge-base --is-ancestor "$sha" "refs/remotes/origin/$branch"
safe_git -C "$repo" -c core.hooksPath=/dev/null checkout --detach "$sha" >&2
[[ "$(safe_git -C "$repo" rev-parse HEAD)" == "$sha" ]]
cd "$repo"
# Temporary HOME is not a security sandbox. Execute only reviewed code.
env -i HOME="$base/home" PATH=/usr/bin:/bin TMPDIR="$base" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 "$python_bin" -B -s gateway/commissioning_candidate.py "$sha" --run-smoke
if [[ "${3:-}" == '--full-regression' ]]; then
  cd "$repo/gateway"
  env -i HOME="$base/home" PATH=/usr/bin:/bin TMPDIR="$base" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 "$python_bin" -B -s - "$sha" <<'PY'
import json, platform, sys, unittest
names = ("test_evidence", "test_evidence_artifacts", "test_evidence_store",
         "test_dashboard_evidence", "test_evidence_screenshots", "test_evidence_gallery")
suite = unittest.defaultTestLoader.loadTestsFromNames(names)
result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
complete = result.wasSuccessful() and not result.skipped and result.testsRun > 0
print(json.dumps({"kind": "isolated_macos_regression", "commit": sys.argv[1],
                  "platform": sys.platform, "architecture": platform.machine(),
                  "tests_run": result.testsRun, "failures": len(result.failures),
                  "errors": len(result.errors), "skipped": len(result.skipped),
                  "regression_passed_without_skips": complete,
                  "owner_data_tested": False, "installation_performed": False,
                  "production_ready": False, "merge_authorized": False}, indent=2))
sys.exit(0 if complete else 1)
PY
fi
