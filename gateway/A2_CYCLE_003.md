# A2 CYCLE-003 — native acceptance remains blocked
Baseline 9ec7fd5fe6bf1f4d1723daeaf2a86dfd66a63529 (PR #53). Two authorized Mac MCP attempts returned Session terminated.
No other scope used, no new adapter, no inference, no paid fallback.
Prior C002 observations are not current billing/quota evidence.

Proven source mismatches: direct resume admitted completed_model_unverified while
RuntimeAdapter refused it; queue only checked provider/scope. Collector rejected
unexpected Codex tool events only after the turn ended. Fixes: strict shared
resume predicate, exact model, canonical session/workspace IDs, private existing
work directory, reject changed returned session, stop owned child on disallowed
item event. Early stop is not OS isolation and cannot undo already-started effects.

New regression tests use temporary records and real synthetic children only.
Standalone sentinel probe uses the pinned official Codex sandbox subcommand
(source: https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/cli/src/main.rs),
disposable HOME/CODEX_HOME, inside/outside sentinels, no inference. Outside read
must be denied, both writes denied, inside read must succeed. NOT_RUN on Mac.
Read-only is not full isolation. Passing this probe alone does not qualify outer
CLI, credentials or process tree. Effective provider model still unverified.

A8 owns integrated dispatch; A6 SharedAdmission owns lease; A3 owns independent
stop. Actual authenticated dispatch, native terminal verifier, native same-session
continuation, actual Mac isolation, fresh billing and quota remain NOT_RUN.
No optional Paseo/Happy dependency. CI is a Linux regression only, not native acceptance.
