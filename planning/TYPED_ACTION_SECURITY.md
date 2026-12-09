# Typed-action security review (A9-02)
Scope: loopback dashboard service actions and project refresh, four fixed
productivity readers, Gateway-owned task records and cooperative cancellation.
This is a local application boundary review, not a penetration test or an
OS sandbox. Existing original terminal connector has separate broader
authorized shell capabilities; this review does not attest those capabilities.

## Verified
- HTTP controls: exact Host, Origin, Sec-Fetch-Site, token and JSON type;
  bounded body, duplicate headers/JSON keys, transfer encoding rejection;
  commissioning record must match service, port and valid past timestamp.
  Three real negative HTTP requests rejected without executing an action.
- Controller: dedicated Docker context, fixed key/action and loopback
  verification; no caller command; competing service gate. No live stop/start
  executed in this round.
- Project refresh: fixed path, lock, saved snapshot retained on macOS TCC denial.
- Productivity: fixed localhost URL, redirect refusal, aggregate projections,
  rank and argument allowlist; both Gateway catalogs commissioned earlier.
- Task records: canonical UUID, matching record identity, regular owned file,
  symlink refusal, bounded read and atomic random-temp replacement.
- Cancellation: cooperative per-task marker, no PID read from saved metadata,
  symlink refusal. Two actual synthetic child processes tested; only owned
  child stopped and independent child stayed alive. No provider inference.
- Logs/evidence: no request body or token printed by dashboard handlers;
  task records remain private local data. No provider credentials extracted.

## Remaining boundaries
- Full permission and authorization review of original terminal tools, planner
  approvals, and provider CLI file-access boundaries not completed.
- Cooperative cancellation does not prove recovery of every crashed or
  orphaned worker; task ownership across projects and lifecycle UI pending.
- Same-user hostile processes are outside the loopback/token trust boundary.
- Saved commissioning evidence is not live service readiness.
- No direct ChatGPT discovery changes or billing changes.

Gateway commit b8da894; dashboard commit f5ab741. Scope tests passed;
A9-02 remains partial until remaining authorization review is resolved.
