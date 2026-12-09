# Integration protocol
A0 owns the shared API and deployment. All workstreams start from the approved
maintenance integration commit in separate branches/worktrees, never from the
independent gateway checkout without coordination. No automatic agent launch.
Each task uses its roadmap ID in branch name, PR title and evidence.
Only A0 merges shared contract, deployment and roadmap changes. Others submit
compatible changes or a proposed contract revision; incompatible changes need
a coordinated version bump. Do not merge generated build output, local state,
private documents, tokens or model files.
Before merge: clean diff, dependency/license review, negative tests, relevant
unit tests, roadmap validation, build, isolated browser checks, and evidence.
Review actual test exit codes; failed or skipped gates are recorded as such.
No force push, blanket permissions, paid APIs, destructive cleanup or competing
desktop manager. User approvals remain separate from technical tests.
Before deployment: record current commit and compiled entry, retain hashed
assets, validate source and runtime version, deploy only approved files.
After deployment: check localhost API contract, legacy fallback, workspace
last exit, relevant browser routes and service state. Do not stop unrelated
services. Rollback by restoring the prior compatible backend and entry file
together, then restart only the dashboard LaunchAgent and verify again.
The workstream owner reports changed files, test output, commit, residual
limitations, and next dependency-ready task. Status is updated by integration
owner only when the acceptance criterion is supported.

## Fixed manifest release
Build from the reviewed maintenance checkout, then run
`/usr/bin/python3 planning/release.py rehearse` for an injected-readiness
failure exercise in temporary staging. The manifest includes all runtime
Python modules, legacy UI, roadmap, service controller sources and the
compiled entry's referenced JS/CSS. Files must be bounded, owned regular
files; symlink targets are refused. A serialized transaction preserves the
prior bytes, verifies staged hashes and restores prior bytes on failure.
New files from a failed attempt are removed only from the fixed manifest.
`dashboard-refine/deploy.sh` builds pinned dependencies and invokes
`planning/release.py apply`. This retains a private timestamped backup
of overwritten release files (not production data), publishes assets before
the entry, restarts only the dashboard, verifies API v1.0, legacy fallback,
asset availability, workspace last exit, unchanged observed service states
and the browser regression suite. On verification failure, restore the
fixed manifest and recheck prior dashboard health. No service volumes,
provider configuration, personal files or other agents are changed.
The staging exercise verifies file rollback, not a forced live outage.
This is not a crash-atomic multi-file transaction; power loss or forced
termination during deployment requires manual restoration from the backup.
No automatic deletion of retained release backups.
The PR checklist is provided in .github/PULL_REQUEST_TEMPLATE.md.
An independent reviewer must attest the exact diff; local testing is not
a substitute for that review.

## Delivery evidence gate
Every accepted task requires a nonempty test statement, explicit remaining
limitation, and at least one valid hexadecimal commit reference. Run
`python3 planning/validate.py` for structural validation and
`python3 planning/evidence.py` to verify that referenced commits are reachable
from one of the two approved local integration branches. This does not
perform a remote fetch, rerun historical tests, attest independent review,
or prove that a commit implements every claim. Backfilled records distinguish
historical acceptance evidence from current runtime observations. The
Roadmap shows expandable evidence, limits, commit links and a filter.

## Shared typed interface
Both approved integration branches contain shared/dvir_productivity.py as
the canonical source at the same path. Compatibility entry points load only
their own checkout's shared module. Shared-only changes must be cherry-picked
to the other branch; planning/shared_parity.py compares file bytes to the
approved local Gateway commit and fails on missing files or drift.
Both the deployment script and direct release apply enforce this gate.
No merge of the entire Gateway into maintenance, or runtime cross-checkout
dependency, is required. Direct ChatGPT catalog remains unchanged.
