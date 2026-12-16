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

Final peer-overlay evidence at 6d8dc8e61ca859f3796282247f41e82854b113af: exact A6 9b269ad0c78d0cc3a485a7ea6eae1e57c4dbe1b2, A3 cc7d4af5b1b92a1d44f8aba29a75e0a1f7a64563, A9 17cd9ad46cde72975d10c15ef8a391f38b4607c3, Mac Python 3.13.15. Gateway 45/45, budget 7/7, A6 12/12. Original unchanged A9 SEC005 direct jobs negative PASS. Actual A2 require_native_execution + actual A6 NativeGate using test-only resolver/authority/quota: out-of-order claim denied, launch claimed, revoked worker denied, valid worker claimed, stale provider denied, lease retained, no provider subprocess. Legacy sentinel again exit 1; restrictive exit 0. All six exact A3 process-group tests ERROR on personal Darwin (getpgid on exited unreaped leader raises ESRCH); A3/A6/A8/A0/A9 notified. Do not count these as passes; group proof still unqualified. No native launch. CLI -c overrides also passed separate no-inference synthetic sentinel. Final shared restrictive_profile_args used by both planned native command and standalone sentinel; actual exec remains prohibited. No owner billing attestation or live native grant commissioned.
