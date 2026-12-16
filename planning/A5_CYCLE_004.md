# A5 CYCLE-004 protected preview
Baseline 12a711fc9f059ba11cbb6e0c13b108a6025a75e2. No live deployment or LaunchAgent change.
Old production apply committed before service readiness. Now explicitly disabled.
Protected preview is a separate local synthetic path. Create a dedicated private
root named dvir-preview-* using init. Prepare from a clean exact Git checkout
with frontend built in that checkout. Selected source files checked against Git
blob IDs; compiled UI hashes recorded and checked via actual HTTP. CI builds
dist from exact candidate; local prebuilt dist provenance is not independently
proven. No old overlay. Generation directories retained; only selected.json
switched using durable C003 journal and health callback before journal removal.
Previous selection is stored in the same journal; explicit rollback rechecks health before committing the prior generation. Interrupted selection reverts previous pointer before serve; if first attempt
there is no approved generation and startup fails closed. Actual A4 create_server,
loopback ephemeral port, private synthetic ledger/catalog, no native provider.
Serve validates expected commit, manifest and files, rechecks health, holds guard
for lifetime. Private browser storage state in session directory, no credential
in stdout. No dispatcher automatically launched; A4/A8 own bounded execution.
Dedicated HOME/cwd and staged imports reduce accidental host access; same-UID malicious processes not isolated by file permissions; A9 must qualify
OS process isolation separately. No remote ingress, auto cleanup or new service.
A0/A9 approval before local commissioning or later production launcher migration.
Commands: python3 planning/protected_preview.py init /tmp/dvir-preview-unique;
prepare ROOT --source CHECKOUT --commit SHA; recover ROOT --commit SHA;
rollback ROOT --commit SHA; serve ROOT --commit SHA. Final integrated SHA and physical phone gates pending.
