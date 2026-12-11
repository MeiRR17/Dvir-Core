# Dvir Workflow: one product, three collaborative agents

## Product contract
A single local gateway and private runtime are the source of truth. The browser, macOS application window and macOS menu bar are entry points into the same product, not separate projects or ledgers.

The native candidate in this directory uses AppKit and WKWebView, opens the existing loopback dashboard at port 18766, and exposes a menu bar connection indicator and shortcuts to the native window and browser. The app includes the gateway source and can start it through an explicit menu action, without using the old checkout. It does not automatically start, stop, replace or install a server. The build produces an ad-hoc-signed candidate only. No automatic login item, public listener or additional network service.

## Shared execution contract
ChatGPT, Astra and Claude work on the same feature backlog, shared acceptance criteria and integrated release. Roles are complementary, not exclusive. All three may implement and review the same feature, subject to the same project-scoped permissions and existing approval gates. Use isolated worktrees or short-lived branches when edits would conflict, then reconcile against the shared integration candidate. Never maintain three incompatible products.

For each joint feature: record the common task ID and base SHA; propose and discuss changes; record actual agent invocations and patch/commit identities; reconcile conflicts; cross-review; run shared acceptance; publish an integrated preview and exact-commit evidence. An unavailable agent is an explicit blocker, not an implied contribution. No automatic main merge or paid inference.

## Build and acceptance
On an authorized Mac, inspect the existing application and local gateway first. Use an unused absolute output path:
```sh
bash gateway/macos/build.sh "$HOME/Downloads/DvirWorkflow-Candidate.app"
```
The CI native-candidate job is configured to build, verify the bundled gateway with an isolated smoke test and upload an ad-hoc-signed ZIP. Download only from the exact reviewed successful run. On the Mac, unpack into a new location, review the source and use the Start local gateway menu item. Python 3.11+ must already be available. The existing private runtime is shared intentionally; no existing checkout or state is overwritten. The first launch is not a notarized distribution, and may require normal macOS approval. Verify independent window, Dock, menu bar, browser parity, disconnected state, reconnect, evidence viewing, archive export, and close/reopen behavior. WKWebView download handling and menu bar operation before login are not implemented in this candidate; browser fallback is available for downloads.

Capture actual Mac screenshots and document the exact code revision. Keep private screenshots local. Existing app discovery, successful native compilation, installation, agent access parity and end-to-end acceptance require independent verification. Do not call the candidate production-ready.
