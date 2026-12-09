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
