# Agent Gateway smoke-test report — 2026-12-09

## Budget confirmation
The account owner confirmed Claude Usage Credits and automatic reload are disabled, and both Codex credit-related switches are disabled. This is user-attested, not independently queried account-side billing configuration. No credit purchase, reset, API key, token export, or additional service was used. Keep future automated task admission fail-closed until current trusted evidence is available.

## Native CLI smoke test
- Claude official login: claude.ai Pro / firstParty. Synthetic task in an empty private temporary directory with safe mode, empty tool set and strict empty MCP configuration returned the requested marker. The result's modelUsage included claude-opus-5 and claude-haiku-4-5-20251001; the main response model still needs explicit stream metadata verification. Do not infer a fallback solely from auxiliary usage. No project content was submitted.
- Codex official login: ChatGPT. The native app-server account and catalog read succeeded in the initial discovery. Two later isolated app-server launches failed before completing the test (timeout/exit); do not claim Astra execution or cross-review yet. Use the documented exec flags or verified app-server configuration rather than passing exec-only flags to app-server.

## Acceptance state
Partial only. Verify exact response model, repeat session, transfer and review, stop/cancel, quota policy integration, safe project scope, then full end-to-end acceptance. No merge to main. Local session identifiers and account identifiers intentionally excluded from this public repository.
