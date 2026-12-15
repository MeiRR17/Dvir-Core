# A1 CYCLE-002 — execution evidence
Tested source: c034c602d07a5e914205b8982eaa35360c078cd1
Source intake parent: e9a35dcac650e945e7e45072269c867bd7808bb3.
Authorized Mac, isolated shallow clone, existing locked npm dependency tree (package-lock byte-identical), Chrome/Playwright, Python and installed Dagu binary. Temporary loopback-only test server, random per-test cookie and CSRF, synthetic input, private temporary SQLite, no real provider calls. No runtime state or private catalog retained in repository.
Build: exit 0. Test process: exit 0.
Observed output:
```
PASS actual A8 Dagu workflow, A10 filtered projects, A6 resource view, A2 denied provider, cursor replay, offline reconnect, reload and closed-tab restore, six artifact receipts
PASS lost HTTP acknowledgment, identical explicit retry, one durable A8 run
PASS real A8 cancel of queued run
PASS fixture isolation, no private cache, unauthorized bootstrap fails closed
PASS approval HTTP contract fixture: exact digest, CSRF, expired disabled, denied response; no approval effect
PASS viewport 360
PASS viewport 390
PASS viewport 412
PASS viewport 768
PASS viewport 1440
PASS viewport 1920
PASS synthetic lifecycle, reload, download, isolation, blocked live submit, manifest and empty CacheStorage
PASS active network-only service worker
PASS version change and reload (intercepted version fixture)
```
Interpretation: actual A8 workflow API/ledger/dispatcher/Dagu with synthetic workflow, actual A6 read projection and A10 filtered projection of synthetic inputs. A2 adapter capability projection uses NoProvider fixture; provider unavailable in UI, no actual inference, native provider admission or resource reservation qualified. Real queued cancellation; running process interruption not tested by A1. Approval route is an intercepted denial test only; no durable approval service in baseline. The browser offline switch simulates network loss; real phone/cellular, HTTPS, principal security, SSE, production crash recovery, deployment and all A9 gates remain unqualified. The original local fixture UI regression passed; existing full production dashboard suite not rerun. No private screenshot, token, goal or host data published. No change to dashboard/server.py or other A0-owned files. First test at 88524a4 passed; final tests at tested source above passed after adding guards and lost-ack/approval checks.
