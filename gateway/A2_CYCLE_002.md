# A2 CYCLE-002 — Native Gateway dependency reconciliation

Status: partial / fixture integration verified; native inference and operational
V0.1 remain NO-GO. Baseline e9a35dcac650e945e7e45072269c867bd7808bb3
(PR #42); source dependency pin b51c110d901d3f6536424199fd2d4fc778e4795b.

## Narrow dependency map
- gateway/jobs.py: native task submission, status/output, cooperative cancellation,
  owned worker lock observation; imports only gateway/runtime.py and stdlib.
- gateway/runtime.py: atomic task records, native stream collection and cancellation,
  quota/overage stops, session metadata, process ownership. Selected from the
  subscription-only source pin with strict official billing evidence checks.
- gateway/budget_policy.py: initial source comparison showed a Claude unknown-quota
  exception; NOT imported. Baseline strict denial_reasons and model allowlist retained.
- Private-approved context capability from the source runtime was explicitly removed.
- test_task_security.py and test_worker_observation.py: focused source regressions.
- No old branch merge; no legacy dashboard, plan engine, MCP registrations,
  scheduler, delegated launch, deployment, shared route or unrelated files imported.

## Contracts and boundaries
ExistingGateway is the official native CLI backend, first provider Codex only;
readiness probes native subscription auth, Plus account identity, available
quota, absent credits and fresh provider-specific official billing attestation.
Old generic owner flags alone cannot admit inference. Missing trusted exact
dispatch callback denies; submit rechecks native readiness and binds provider,
model, scope, effort, previous task and request digest. The worker additionally
checks billing/quota under the provider lock. This does not certify authentication
of the controller, isolation, atomic live admission, or provider model identity.
Native App Server account RPC is used by the existing quota probe. Actual
inference implementation is the existing official Codex CLI, not a completed
App Server inference adapter. Codex configured session metadata is not proof
of exact effective model. The Adapter refuses resume after unverified completion.

FixtureBinding explicitly rejects non-fixture backends. It uses A8 Ledger run
identity / definition + input digest / node attempt / token, A6 Router reserve
and recheck of the selected Codex worker/provider, and A2 session/turn mapping.
A4 RuntimeBridge -> actual A8 WorkflowAPI for submission and event replay.
The tests use a simulated worker claim inside A8's private test ledger and a
fixture provider; not a Dagu provider action or a real account. No changes to
A8/A4/A6 source. A2 observation events are appended to A8's authoritative run
cursor; separate fixture stop authorization permits cancellation after effect
revocation. Cancellation request != confirmed termination. One lease remains
reserved across continuation; uncertain dispatch never triggers retry/release.
Separate SQLite databases do not provide a cross-store atomic commit: a crash
between reservation and binding can strand a lease. This is intentionally
fail-closed, requiring reconciliation, not automatic reassignment. A8/A6/A9
must qualify actual worker fencing, authenticated identity and lease lifecycle
before any live binding. Existing direct MCP handlers are not commissioned by
this change and cannot be exposed as a substitute for those gates.

## Observed qualification
On the authorized Mac: Codex CLI 0.175.0; subscription True, billing False,
native included quota available, eligible False. No inference or live task.
The new official billing reader also rejects stale, legacy-only, symlink or
non-private evidence. No attestation fabricated or modified.
33 gateway tests, 7 unchanged budget policy tests and 5 A6 router tests passed
after final policy tightening. A8 workflows suite (24 tests) passed during
integration; fixture composition tests exercise actual A8/A4/A6 modules and
synthetic same-session continuation, replay, duplicate submission, cancellation,
revoked effect grant, stale resource observations, and retained unknown lease.
Existing real OS child cancellation and held/released worker lock tests included.
No claim of a real provider turn, live provider resume or end-to-end mobile test.

## Optional Paseo/Happy track
Paseo v0.21.5 (64cadf189b75995e11d61016ea9b2ec940967a97),
Happy cli-1.2.5 (4beb3543cfdeb507be838016996f7a0f65cf7b49):
registry metadata returned both exact versions and SHA-512 distribution
integrity values. Paseo CLI declares Node >=22.16.0; Happy metadata did not
return an engines field. Package bytes, dependency graph, build, runtime
installation, same-task live comparison and mobile pairing remain unqualified.
No wrapper chosen, no mirror, no installation or external pairing. This track
does not block direct Codex pilot.

## Next exact gates
A0/A9 review the dependency delta and trust boundary. A6/A8 bind a real worker
attempt and durable lease to exact authenticated dispatch and independent stop.
Owner provides fresh official billing observations (no extra credits, no auto
reload, zero balance); verify provider/model eligibility and actual isolation.
Only then run one bounded synthetic Codex task, verify session continuation
and actual response identity, cancellation and restart/replay. No paid fallback,
model substitution, private context, new ingress, production deployment or merge.
