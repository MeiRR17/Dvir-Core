# A8 CYCLE-002 — one end-to-end synthetic workflow

Baseline: e9a35dcac650e945e7e45072269c867bd7808bb3 (PR #42).
A0 instruction: issue #18 comment 7750331125.
Native execution: Dagu 2.27.0 on authorized personal macOS, Python 3.9.6.
No provider inference, credential access, installation, deployment, new template,
editor, public endpoint, or paid fallback.

## Composition and source of truth

- A4 RuntimeBridge submits the existing P01-fixture to WorkflowAPI in explicitly
  selected integrated fixture mode. API checks the exact copied request, while
  the ledger binds definition, goal, key, principal, project and fixture mode.
- A8 SQLite owns the run UUID, the deterministic task UUID derived from run +
  execute node, attempts, monotonic event stream, artifact digests, resource
  receipts and mapping to A2 session/turn/provider references. A2 retains its
  native observation journal; its events are replayed idempotently into the
  canonical run using the persisted provider cursor. A9 retains its policy
  journal. Neither peer journal is a second workflow scheduler.
- Dagu actually schedules the six existing steps. First execute attempt fails
  without an effect; second goes through actual A9 authorize_fixture, A6 Router
  reservation and A2 RuntimeAdapter using a fixed local durable synthetic
  provider backend. The fixture approval is bound to run/task/definition/input
  and is NOT a real provider dispatch permit.
- At baseline, A6 Router is exercised with explicitly synthetic observations
  in the private fixture. In the temporary cross-branch qualification with
  A6 #48, SharedAdmission.reserve_fixture and settle use the same canonical
  database/lease identity without native quota or billing observations.
  Do not wrap this integrated dispatcher in ResourceDispatcher or reserve
  the same node again via ResourceRuntime.
- Release occurs only after known terminal synthetic task evidence or a
  proven never-submitted fixture. Unknown acknowledgement retains lease.
  On dispatcher crash, fencing blocks old checkpoints and a known A2 turn
  resumes observation without dispatching a second task.
- Final artifact includes canonical task UUID and verifies its content digest
  against the A2 receipt, not only the engine exit code.
- The local fixture's policy, resource and agent journals are not one atomic
  cross-store transaction. Incomplete admission/session intent fails closed;
  unknown outcome can retain a lease pending explicit reconciliation. Production
  identity, atomic approval/reservation/dispatch, independent stop and worker
  isolation still require A0/A2/A3/A4/A6/A9 integrated qualification.

## Observed results

| Command / scope | Observed |
|---|---|
| python3 -m unittest workflows.test_workflows workflows.test_integrated_fixture -v | 30 passed, 0 skipped, exit 0, 43.944 s |
| python3 -m unittest discover -s dashboard -p test_workflow_actions.py -v | 5 passed, exit 0, 0.006 s |
| A6 #48 pinned source overlay, python3 -m unittest workflows.test_integrated_fixture -v | 6 passed, 0 skipped, exit 0, 23.638 s |

The overlay used only dashboard/resource_admission.py from A6 commit
10d08532a7382083742f306401ef84ac56d39211, Git blob
21de701c92e645e28edd052618844266a21d6fec, in the isolated worktree.
It was removed after testing and is not committed here. The first overlay
run had 3 failures (timestamp freshness race); capture observed_at before
calling SharedAdmission, then all six passed. The baseline 30+5 run preceded
that one-line overlay-specific fix. The six tests are repeated, not six
additional unique tests. No CI or independent review is claimed.

Actual native tests:
1. A4 -> A8 -> Dagu -> A9 -> A6 -> A2 -> review/fix/verify/deliver:
   exact duplicate request returns same ID; changed input denied; first safe
   retry; exactly one provider task; one final receipt; event pagination;
   second run succeeds after release; cross-principal status denied.
2. Cancel active known A2 task: request is not completion; terminal observed,
   lease released, no delivered artifact.
3. SIGKILL dispatcher after acknowledged A2 submission: fresh dispatcher
   restores canonical ledger, third node attempt observes same task, plan
   not rerun, one provider submission and release.
4. SIGKILL after cancel request: new dispatcher reconciles cancellation and
   releases the known terminal fixture task.
5. Synthetic lost acknowledgment after durable backend submission: outcome
   unknown, no blind resend, one task record, reservation retained, no final
   receipt.
6. A9 fixture stop flag: deny before resource reservation or agent session.

The first complete integrated run recorded 31 canonical events and a verified
artifact; the final test suite checks exact task/output binding and unique
event IDs rather than relying on this earlier count.

## Remaining gates — NO-GO for live Codex

A2 #50 fa860a3b974b04fb491de11f0d79b38695f07471 explicitly reports official
billing admission false; no inference. A9 #46 and A3 #44 require independent
security/worker qualification; A4 #51 scoped MCP candidate and A2 #50 latest
runtime linkage still need combined A0 review. The baseline A9 policy does
not grant actual provider execution. A6 #48 fixture overlay passed, but
native entitlement and production dispatch are not established. No real
Codex task launched. No public HTTP or remote mobile acceptance, network
partition, OS power-loss or external-effect exactly-once guarantee.
A0 owns all shared route binding and merge. This is one integrated local
synthetic pipeline, not a deployed autonomous product.
