# Private capability inventory

The v1.3 inventory module is local-first and dependency-free (Node.js 20+ on macOS/Linux). Only generic code and synthetic tests belong in GitHub. The local CLI uses ~/.dvir-shopping-private/inventory.json, an owner-only directory (0700) and file (0600). This is filesystem permissions, not encryption. Do not sync it to a public repository. The CLI refuses nonprivate permissions and symlink inventory paths. A failed/crashed write can leave a lock directory; inspect it and ensure no writer is active before manual removal. No credentials or financial records belong here.

Run from skills/shopping:
```sh
node --test inventory.test.mjs
node inventory-cli.mjs list
node inventory-cli.mjs set example-capability owned_adequate
node inventory-cli.mjs assess example-capability confirmed
```

Use stable semantic capability keys rather than brand names; agent resolves synonyms before calling the exact-key evaluator. Statuses: owned_adequate, owned_insufficient, missing, declined, deferred, unknown. Record explicit user corrections; never assume missing from lack of evidence. Known adequate, declined, deferred or missing prerequisites block unsolicited recommendations; unknowns and unconfirmed incremental benefit remain conditional. eligible_for_research is not purchase approval. Newer corrections replace previous status. Actual data is not initialized or uploaded by this code. The CLI is an optional local adapter; chat without local access must use authorized private context and report persistence limits. Do not print private lists into public logs or commits. No automatic account synchronization.

## Explicit feedback

Pass a JSON array of structured events to `node inventory-cli.mjs feedback` through stdin from an authorized private source. Each event has `source: "explicit_user"`, `scope: "capability"` or `"product"`, `key`, `status`, and `observedAt` (ISO timestamp). Product statuses: declined, deferred, unknown (clear exclusion). Capability statuses are the inventory statuses above. Product keys must identify the exact offer or variant consistently; the agent must normalize keys before calling the evaluator. The `assess` JS API accepts optional `productKey`; the CLI supports `node inventory-cli.mjs assess-product KEY PRODUCT_KEY confirmed|unconfirmed [PREREQUISITE ...]` as well as capability-only `assess`. A batch is saved atomically, old timestamps are ignored, duplicate events are idempotent, equal-time conflicts fail without writing. This is explicit rule-based learning, not model training. Run `node --test inventory.test.mjs feedback.test.mjs` for regression checks. Do not persist raw feedback text or use shell history for private event payloads.
