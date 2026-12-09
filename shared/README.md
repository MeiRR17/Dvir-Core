# Shared productivity contract
The versioned dvir_productivity.py module is the canonical implementation of
the four fixed local read-only productivity operations. Both integration
branches carry the same shared source at the same path. Change it through a
reviewed shared-only commit, cherry-pick that commit to the other branch,
and run both suites and the cross-branch parity gate. Never import a module
from a neighboring live checkout or dynamically download it at runtime.
Wrappers resolve the module inside their own checkout. No provider calls,
extra listeners, new permissions, or raw MCP forwarding are introduced.
