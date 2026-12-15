# A8 — Universal Workflow Engine / CYCLE-001

**Status: isolated, real Dagu fixture qualified; operational release NO-GO.**
A0 architecture: `bb4294a5ce88521bc92a573196a0d9a920fca15c` (PR #31).
Reviewed maintenance parent: `c1507142993c258d33cf128c9c29aafbdaf4e04c`.
Workstream #26; A8-02/03/07 remain partial until accepted by A0/A9.

## Implementation boundary

- Additive Python 3.9+ standard library package. Existing dashboard Dagu
  health workflow and APIs unchanged; no new packages, daemon, ports, schedules,
  provider inference, installations, deployment, configuration or main merge.
- `contract.py`: Dvir-owned strict WorkflowDefinition v1 JSON; version,
  digest, typed input/output shapes, action references, DAG, per-step timeout,
  attempts, capabilities, approval and evidence flags, zero budget and one worker.
  Reject unknown fields, missing/cyclic/duplicate dependencies, disconnected final
  nodes and unsupported limits. JSON is a YAML subset; arbitrary YAML syntax is not
  parsed. The 14 immutable versioned JSON templates are intentionally draft-only.
- `ledger.py`: private SQLite transaction before acknowledgment; unique
  (principal, project, request_key), exact input/digest conflict detection,
  append-only events, canonical UUIDs, checkpoints with SHA-256, scoped state,
  explicit pause/cancel requests, durable queue and fencing.
- `runtime.py`: compile the exact allowlisted fixture into Dagu native YAML with
  explicit dependencies, one active step, bounded attempts/timeouts and isolated
  Dagu home. Dagu schedules internal steps. One locked dispatcher owns the
  durable FIFO queue; no competing global production scheduler.
  Only the fixed synthetic action mapping runs, with no network or shell from
  user text. Real execution uses Dagu; planner/reviewer are deterministic
  fixture functions, not provider inference. First execute attempt deliberately
  fails without an effect, then succeeds; review identifies a missing check,
  one bounded correction, independent deterministic verification, receipt.
  An engine exit 0 alone cannot complete a workflow.
- On process failure, reconcile durable receipts, fence old attempts, and only
  replay uncommitted pure fixture actions within attempt/deadline bounds.
  Pausing is cooperative at a checkpoint. Cancellation request is distinct
  from confirmation. Old child processes may overlap briefly after dispatcher
  loss; atomic ledger fencing prevents stale fixture writes. No guarantee of
  exactly-once external effects or arbitrary descendant process termination.
  Unknown external effects are NOT supported and live external actions are denied.
- `api.py`: trusted in-process service, not a deployed HTTP endpoint. Matches
  A4 RuntimeBackend submission/status/events/artifacts/cancel, adds pause/resume,
  templates and graph. `graph.py`: React Flow nodes/edges/positions, validated
  immutable source digest. No editor installation or frontend change.

## Run the isolated qualification locally

From the checkout, using an already installed Dagu:

```sh
python3 -m unittest workflows.test_workflows -v
python3 -m unittest discover -s dashboard -p test_workflow_actions.py -v
root="$(mktemp -d)"
python3 -m workflows.cli submit "$root" demo 'Synthetic report'
python3 -m workflows.cli drain "$root" --max-runs 1
# Pass the returned canonical UUID:
python3 -m workflows.cli state "$root" RUN_UUID
```

The test suite has explicit real-Dagu cases; these skip when the binary is not
present. The committed qualification evidence reports actual runs, not skipped
tests. State remains in the explicit private directory; do not commit it.
Batch drain is bounded to 1–32 runs and exits when the queue is empty; it is
not a permanent service or approved remote worker.

## Proposed API contract for A0/A1/A4

All authenticated identity and authorization inputs come from trusted controller,
never from request fields. The fixture principal/project are local-only.
`submit(principal,project,request)` requires exactly:
```json
{"workflow_id":"P01-fixture","definition_digest":"<sha256>","idempotency_key":"client-key","inputs":{"goal":"Synthetic report"}}
```
Returns `{"run_id":"canonical-uuid"}`. A reused key + same exact payload returns
same run; changed payload is rejected. `status` returns schema_version,
definition_id/version/digest, run_id, project, state, engine_ref, deadline, reason,
node IDs/status/attempt counts/output/digests, last_event_sequence and zero
incremental budget. No provider claim. `events` and `artifacts` take an exclusive
cursor and 1–100 page limit; return items, next_cursor, has_more and
last_event_sequence. Artifacts are node-output digest receipts, not external
files; final receipt includes artifact content/digest in the authorized status
projection. `pause`, `resume`, `cancel` return authoritative request state.

Suggested A0-owned routes (not implemented/listening):
`POST /api/v2/workflow-runs`, `GET /api/v2/workflow-runs/{id}`,
`GET /api/v2/workflow-runs/{id}/events?after=N&limit=M`,
`GET /api/v2/workflow-runs/{id}/artifacts?after=N&limit=M`,
`POST /api/v2/workflow-runs/{id}/{pause|resume|cancel}`,
`GET /api/v2/workflows`, `GET /api/v2/workflows/{id}/graph`.
A0/A1/A4 must bind authenticated principal/project and CSRF, consistent errors,
and SSE/event replay under the existing approved gateway. Do not enable remote
mutations or infer production progress. No v1 contract change.

## Peer integration and explicit gates

A4 actual source from PR #37, commit
`88a2edcbd6479066ef93c3639f496c2c7365b5ac`, blob
`b6741b50513e7d3aef5c790da70acc01039879bb`:
`python3 -m workflows.qualification_a4 /approved/path/runtime_bridge.py BLOB_SHA`.
The script verifies the Git blob before importing the reviewed source, then
tests actual bridge -> A8 API -> actual Dagu on a synthetic fixture. No network.

A2 #40 (`bc508592b3bbf7d70212e2c9f25b0340e5eb5694`): RuntimeAdapter
create_session/start_turn/reconcile/events/cancel are the intended worker
boundary. ExistingGateway requires verified billing/auth; its current report
explicitly denies admission and project execution. No fake provider substitute.
A6 #39 (`aeced074c47cb016bea3f2c1c6ac10b8ef93dbe2`): route + reserve,
release only after confirmed terminal, zero incremental spend, fresh observations.
A9 #36: qualification_policy.authorize_fixture explicitly returns no
dispatch permit. Production admission must combine controller identity, exact
project/capability/grant, local policy, A6 lease and A2 native entitlement in
an A0-approved transaction. Those interfaces are not production-bound here.
A4 capability catalog and remote registration remain subject to A0/A9.
All 14 non-fixture templates deny execution; actual agent, release, transfer,
spending and other external effects are not admitted. Human approval flags
exist in the definitions; durable human-approval execution and enforcement
remain a shared contract gate. Do not treat a fixture's allowlisted principal
as authentication. No Android/mobile, real network loss, live account action,
or production deployment acceptance.

Reconcile with the existing Workspaces scheduler/Agent Gateway after A0 review;
the private fixture DB must not become a second independent production queue.
Keep A8-02/03/07 and V0.3 pending until external reconciliation, provider
eligibility, shared approvals, integrated transport and independent A9 acceptance.
