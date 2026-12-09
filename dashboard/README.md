# Dvir-Core dashboard

Read-only local control center based on Tabler 1.8.2 (MIT; vendored compiled CSS and upstream release license, npm integrity verified). No external browser requests, private credentials, public bind or action endpoints. Run `python3 install.py` to install the per-user LaunchAgent and open http://127.0.0.1:8766/. Run `python3 install.py uninstall` to stop it. Live disk and workspace sample; latest stored storage scan is separately dated and may be partial. Tool detection means a selected executable/app exists, not that integration is healthy. Registry entries without a path probe remain not checked. Local-only, no cross-device access or remote writes. Refresh every 30 seconds while open; server caches for 15 seconds. Future adapters: agent status, GPU, projects, model dependency checks, cleanup approval and historical monitoring.

### Agent Deck adapter
The overview reads aggregate session status from the local Agent Deck CLI.
Counts describe Agent Deck-managed sessions only, not existing ChatGPT/Claude
browser sessions. No session creation, account linking, or automatic prompt
approval is enabled. Batch-three adoption evidence is collected by
`python3 maintenance/adoption_batch3.py`. Syncthing is installed but no folder
is shared or synced. Installed alternatives are not launched together by default.

### Dagu maintenance workflow
Run `python3 maintenance/workflow_health.py` from the repository. The fixed
workflow inventories scratch/exports/deliverables and verifies the local
dashboard API and workspace service. Results are written to private local
state and shown in the overview. No scheduler, cleanup, or remote endpoint.

### Periodic system health
`python3 dashboard/install_resource_sampler.py` installs the separate per-user
`com.dvircore.resource-sampler` LaunchAgent. It runs a bounded read-only sample
on login and nominally every 60 seconds while the user session is awake.
CPU utilization uses a one-second difference of native Mach host CPU tick
counters. CPU load is separate. Memory free percentage is the macOS
memory_pressure query, not a count of unused physical RAM. Swap is converted
from sysctl to bytes. Missing observations remain null. Collection duration
is wall time, not CPU overhead. History retains at most 1,440 samples within
24 hours; no network, process control or application inventory in the sampler.
The dashboard reads history and does not write it. To disable, use
`python3 dashboard/install_resource_sampler.py uninstall`; existing history
remains. Sleep, logout and missing probes cause gaps rather than interpolation.

### Process diagnostics and threshold observations
The sampler retains only a latest snapshot of the current user's process
executable basenames, CPU percentages and RSS bytes. It does not retain
arguments, full paths, PIDs or a historical process list. Each ranking is
limited to 12 rows. CPU estimates are from ps, not the host tick-delta
measurement, and can exceed 100% for multicore processes. RSS includes shared
pages. Collector CPU time is getrusage self plus completed children during
collection, excluding interpreter startup and subsequent snapshot writes;
wall time is measured separately.
Incidents are derived from the rolling 24h host sample history. Three
consecutive threshold observations confirm an incident; two observations
beyond the recovery boundary resolve it. Initial thresholds: disk 90/88%
used, host CPU 85/75%, macOS memory diagnostic 15/25% (low/high).
Missing observations or gaps over 180 seconds interrupt an incident, never
claim recovery. Old incidents expire with the sample window. No notification
delivery, process termination, or resource policy changes. Thresholds are
initial design choices, not validated workload-specific limits.

### Storage review and restore rehearsal
The cleanup queue is an explicit allowlist of exact target names and policies.
Unknown targets and policy mismatches are excluded; model and personal
directories remain protected. Allocated measurements, logical duplicate bytes
and actual reclaimable physical bytes are distinct; targets may overlap.
The scanner skips symlink ancestors in configured roots and other mounted
filesystems within a scan, checks file identity and bounds full hashing.
These are read-only safeguards, not an authorization to delete files.
Use the approved terminal for a fresh scan; saved data can be partial.
`python3 maintenance/backup_verify.py` verifies three committed planning files
through encrypted Restic backup, repository data check, restore and SHA-256
comparison in a temporary local repository. Only aggregate evidence is retained.
The rehearsal is not an independent backup destination or a production backup.
The user must approve actual cleanup candidates and backup scope/destination.
