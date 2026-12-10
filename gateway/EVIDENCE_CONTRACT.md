# Workflow evidence contract

Status: proposed implementation contract; not a deployed feature.

Every workflow run must distinguish planned, model_reported, executed, verified, failed and blocked. Model output alone cannot establish execution or verification. A verified claim requires a controller-observed check tied to the run and its acceptance criterion.

## Evidence records

Required fields: run_id, step_id, evidence_id, observed_at_utc, source, claim, status, acceptance_criterion. For file artifacts include project-relative path, byte length, SHA-256 and media type. Record the exact commit SHA when available. Missing evidence remains explicit; never substitute a mock screenshot for a live result.

Screenshots are optional evidence captured only from an approved application or test surface. Store locally in a run-specific evidence directory outside source control by default. Do not capture credentials, unrelated windows or private content; require scoped approval for capture and external transfer. Do not expose arbitrary filesystem paths via the dashboard. Reject traversal and symlinks escaping the approved root. A screenshot proves visible state only, not backend correctness.

## Dashboard acceptance

Show per-step status, evidence origin, timestamp, acceptance criterion, artifact availability and commit reference. Distinguish historical evidence from fresh checks. Display missing or failed checks without counting them as successes. No public endpoint or paid API is required.

## Implementation sequence

1. Add local evidence schema and validation with synthetic fixtures.
2. Add controller-owned artifact registration and digest verification; reject unapproved paths and invalid transitions.
3. Integrate bounded audit results with evidence records.
4. Add read-only dashboard evidence views, then approved screenshot capture.
5. Run local end-to-end tests including missing artifact, tampering, traversal, symlink escape, failed check and privacy cases. Capture a real dashboard screenshot only after approval and successful execution.

Do not merge to main without approval. This contract does not extend existing execution or provider permissions.
