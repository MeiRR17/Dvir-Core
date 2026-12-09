# Dvir-Core Control Center — Refine
MIT Refine 5.0.12, React, React Router and Vite. Locked npm dependencies.
The existing localhost backend serves the static production bundle; no new server, account, paid API, or remote exposure. Refine telemetry disabled.
- Main: http://127.0.0.1:8766/
- Refine: http://127.0.0.1:8766/refine/
- Legacy: http://127.0.0.1:8766/legacy/
- Live system data: /api/status via Refine Data Provider. Service mutations use the existing same-origin, token-protected allowlist, with user confirmation.
- Projects: bounded read-only saved Git metadata; run `python3 dashboard/project_inventory.py` from the repository in the approved terminal to refresh. No remote fetch or repository changes.
- Resource history: dedicated local per-user LaunchAgent, nominally every minute while awake and logged in, up to 24 hours. Missing observations remain null; no fabricated history. See dashboard/README.md.
- Verification and active state are separate; deployment evidence is not full integration.
- Browser test: `node dashboard-refine/tests/browser.cjs` uses the existing isolated Playwright setup. Mutation request is intercepted; the real backend lifecycle was verified separately.
- Deploy: `dashboard-refine/deploy.sh` with the existing dashboard service already installed. Fallback: use /legacy/ directly. For root fallback without changing code, move the generated runtime refine/index.html to a backup name and keep assets; root then serves the legacy page.
- Pending: richer project remote metadata, tool provenance/license details, account setup, actual automation runs, continuous historical collection, and cross-device access.

## Control Center design system
The Refine interface uses a locally bundled Lucide icon set, grouped navigation,
persistent light/dark appearance, keyboard search (Cmd/Ctrl+K), a live operations
overview, and responsive layouts. Dashboard cards distinguish measured
capacity, current service state and historical verification evidence.
No simulated charts or external font/image requests. The prior compiled
entry page is backed up locally in the runtime directory as
`refine/index.before-design-refresh.html`; prior hashed assets are retained.
Browser regression coverage includes 390–3440 px viewport widths, persistent
appearance, global search, detail navigation, and isolated mutation validation.
