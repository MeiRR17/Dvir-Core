# A9 CYCLE-002 independent integrated qualification

Source pin: e9a35dcac650e945e7e45072269c867bd7808bb3, PR #42. Test-only branch: all product source files unchanged. No live host actions, provider calls, paid services, new ingress or private data.

Independent tests exercise actual A3/A4/A8 fixture interfaces, A6 reservation, release rollback, and mandatory negative release gates. Assertions of unmet gates are not expected failures. Static legacy MCP and missing dependency checks are source contract checks, not live authorization tests. Abrupt-release test is limited to a disposable fixed-file transaction, not a production outage or full release command. Real Dagu tests may be skipped if the binary is absent; do not count those as pass.

## Mobile-to-Mac acceptance protocol (NOT_RUN until prerequisites)
1. A0 approves exact integrated revision, authenticated endpoint and personal worker enrollment. Verify actual Mac worker identity and local policy, approved project, provider/model and zero-cost subscription with fresh native quota and account billing evidence. Verify every applicable negative gate and safe emergency stop. Do not use a raw terminal.
2. On real Android, open approved authenticated client, submit bounded synthetic task with unique idempotency key; persist receipt before acknowledgment. Record run ID, timestamps, exact version and worker identity privately.
3. Close client and disconnect/reconnect on authorized network. Reopen same run, replay events from saved cursor, verify monotonic sequence and actual artifact digest independently against worker output. Repeated submit must not duplicate effect.
4. Verify unauthorized scope refused; exercise separately authorized cancellation on harmless active fixture; distinguish request and terminal confirmation. Test on Wi-Fi and cellular only with approved ingress.
5. Record sanitized evidence and owner confirmation. No mobile screenshot or simulated browser alone counts as acceptance. If prerequisites fail, stop without provider inference.

A0 owns integration and release. Report actual CI logs separately; no release is approved by this document.
