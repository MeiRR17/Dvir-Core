# A6 — Resource Intelligence CYCLE-001
Additive contract implementation against the existing A6 workstream. Reuses dashboard/resource_sampler.py; no second sampler, server, or deployment. Private Usage-Analytics owns usage.v1. Core owns policy and durable one-job reservation. No runtime state belongs in Git.

## A1/A2/A8 contract proposal (A0 integration approval required)
Python API dashboard/resource_intelligence.py:
- dashboard_view(registry, usage): private read-only versioned summary for A1; unknown/stale explicitly represented. A0 may expose over existing authenticated API only.
- route(task, registry, usage): side-effect-free admission for A2/A8.
- Router(private_sqlite).reserve(task, registry, usage): atomically admit and reserve exactly one job; duplicate task IDs blocked across restarts. release(lease, confirmed_terminal=True) only after authoritative terminal reconciliation. Unknown outcome remains blocked.
- resource_worker_probe.py --worker worker-local: one sample via existing macOS sampler; no enrollment/authorization implied. GPU utilization unknown until supported collector. No other hosts scanned.
Registry v1: workers with alias, observed_at epoch, availability, explicit authorization, capabilities and allowed data classes, CPU busy percent, memory free percent, disk free bytes, optional RAM/swap/GPU. providers with alias, quota_pool_id, authorization, verified subscription mode, observed_at, extra_billing_disabled and billing_observed_at, capabilities and data classes. approvals bind project/worker/provider/capability/data class and expiration; trusted private policy service must verify owner identity, action digest and revocation before supplying approval (not job input). All defaults fail closed.
Task: id, project, capability, data_class, extra_spend_usd=0. Usage v1: normalized quota rows with native source, account scope, pool, window minutes, observed_at, window_end, percent and evidence. Both 5h and weekly windows required. No inference from logs or stale reset. Unknown blocks. Initial TTL host 120s, provider/quota/billing 300s, disk reserve 20 GiB, memory free >=15%, CPU <=95%: provisional safety defaults, not measured safe concurrency.
No automatic paid API fallback, reset, account switching, launch, or owner setting modification. No automatic authorization renewal. Runtime dispatch/interrupt and existing HTTP integration remain A0/A2/A9 integration gates; this library cannot stop arbitrary externally launched jobs.
Tests: cd dashboard && python3 -m unittest test_resource_intelligence -v
Private inputs/outputs must stay outside Git; public synthetic tests only. Do not add real account/host identifiers, balances or logs to issues, PRs or CI.

Integration review branch is based on the current maintenance integration tip; prior A6 branch preserved. Dashboard quota windows are private, authenticated-only data, never publish them.

Private registry persistence: dashboard/resource_registry.py (atomic owner-only file, explicit schema, default empty, rejects unknown fields and duplicate resource aliases). Caller must authenticate owner and enforce policy; no registry writes are exposed remotely.
