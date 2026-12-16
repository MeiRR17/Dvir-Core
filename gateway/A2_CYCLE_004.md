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

## Peer handoff update
A6 PR #66 head 8a170f962e5370bbc4755568c56678741355973b supplies NativeGate.claim(launch|worker|provider, exact_request, native_task). Existing gateway now invokes these exact one-use stages; no second store. Worker checks request digest, model, scope, effort, previous task and UUID against its queued record before independently resolving the gate. The resolver intentionally raises at this pin: no trusted cross-process native grant issuer and containment commissioner exists. A6 stage tests are not a commissioned live path. A3 #68 provides OwnedProcessGroup/TerminalVerifier; no native spawn is authorized until containment, compatible interpreter and exact terminal verifier are integrated. No alternate scope or mocked positive result treated as real proof.

## Personal Mac result and further peer integration
On exact 0cb692fea767b543f81ed48a11a72b6b7b6e38f0 git archive, authorized personal Mac, Codex CLI 0.175.0, Python 3.11.18: 44/44 Gateway, 7/7 Budget passed. Legacy: inside_read=true, inside_write=false, outside_read=true, outside_write=false, symlink_read=true, traversal_read=true, intact=true, inference_calls=0, exit=1. Named profile: inside_read=true, inside_write=false, outside_read=false, outside_write=false, symlink_read=false, traversal_read=false, intact=true, inference_calls=0, exit=0. No active checkout/config/service change. This qualifies the exact standalone tool sandbox on the personal host, not outer provider process isolation or native commissioning.
A6 peer feedback: A9 original mock of jobs.r bypassed a guard looked up through that object. Import exact request and native claim guard independently from runtime; original assertion not changed. A3 #68 exact owned-group helper adopted in native provider collector before any poll/wait; unsupported interpreter denies, unknown process proof is not terminal, no lease release by A2. Personal Mac has Python 3.13.15 and 3.14.6 with waitid already installed; 3.11/3.12 lack it. No interpreter install or service migration. Native controller resolver remains deliberately unavailable; the historical actual provider command must not be enabled before isolated native launch configuration and independent containment are commissioned.
