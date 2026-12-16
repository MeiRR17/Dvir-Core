# A5 CYCLE-003 REL-001 candidate

Base 9ec7fd5fe6bf1f4d1723daeaf2a86dfd66a63529. No live installation or deployment. Private journal persists
complete hash-validated preimage before runtime mutation. Each file is fsynced,
renamed and parent directory fsynced. Recovery restores all preimages, including
absent files, before removing/fsyncing the journal. Recovery is repeatable after
a second crash. A corrupt journal blocks startup; no silent discard. The guard
is held by the stable launcher across exec for the entire server lifetime.
Only fixed-manifest files are changed. Temporary orphan files can remain after
SIGKILL; no automatic cleanup of unknown files. This tests process termination,
not physical power loss or filesystem hardware guarantees.

**Required A0 migration before apply** (NOT executed): stop/unload only dashboard,
verify process gone and current release coherent, retain original plist backup;
copy reviewed planning/release.py byte-for-byte to private maintenance/
release-launcher.py (mode 0600), atomically update the existing LaunchAgent's
ProgramArguments to /usr/bin/python3, absolute launcher path, serve; bootstrap
and verify existing v1 health. Never run a direct server concurrently. Apply
refuses a mismatched launcher/plist. A0 must confirm actual loaded process uses
the guard before any deployment; no auto migration. On reboot launcher recovers
before importing mutable server. A crash while dashboard is unloaded may require
manual bootstrap; no mixed version is served via guarded path. File-level
commit happens before live readiness; failure of live health triggers durable
rollback, but crash in the gap may leave a coherent unqualified candidate;
do not treat this as release acceptance. Mac/APFS and launchctl migration
must be independently tested before production. Existing direct entrypoint is
not safe if bypassing launcher; A0/A9 must enforce the service configuration.
No new production data migration or port exposure.

CI uses exact candidate descendant of baseline, pinned Dagu 2.27.0 archive SHA
from upstream release metadata, mandatory no-skip real tests, unchanged A9
assertion with documented recovery call. A9 owns independent requalification;
phone preview deferred until Backend and A9 approval.
