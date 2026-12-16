# A2 CYCLE-004 — mandatory native execution safety
Baseline 12a711fc9f059ba11cbb6e0c13b108a6025a75e2. A0 real personal Mac legacy sentinel failed: outside_read=true.
The personal Mac MCP returned HTTP 429; no alternate project, private files,
installation or service changes. No provider inference.

SEC-005 containment: direct jobs.agent_submit, standalone worker, runtime.agent_prompt
and ExistingGateway.submit now fail closed before any execution subprocess. Queue
and worker/actual Popen call sites contain explicit mandatory rechecks. The existing
NativeGate callback and receipt do not prove current grant across processes;
the A4 pilot grant is fixture-only. No fake grant, configuration flag, new adapter,
or second scheduler. ExistingGateway rejects before reserving an A6 lease. This is
a native execution interlock, not completed positive native admission. A6/A8/A3 must
integrate a durable exact grant/reservation/fence verifier and independent quiescence
before lifting it, through reviewed code, not an owner boolean. Direct read-only account
diagnostics remain separately available; no inference. Existing synthetic preview unchanged.

SEC-004 candidate: official Codex 0.175.0 named permission profile with minimal OS read
and explicit temporary workspace read, no broad root/home read, no write, network false.
Original inside-read, inside-write, outside-read, outside-write, intact sentinels checks
preserved; symlink and traversal added. Upstream:
https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/config/src/permissions_toml_tests.rs
https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/core/src/config/permission_profile_tests.rs
https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/cli/src/main.rs
Hosted macOS CI downloads a checksum-pinned official CLI in runner temp only, no credentials,
services or system installation. This tests the tool sandbox; not outer CLI isolation,
actual personal Mac, credential exposure or escaped processes. No production native
command switched to this unqualified policy. Native remains NO-GO, independent gates
and actual billing/quota evidence required. A0 to rerun the unchanged-strength probe
on authorized personal host from exact candidate after CI. A3 terminal verifier remains
separate. No claim of full SEC-004/005 closure until independent acceptance.
