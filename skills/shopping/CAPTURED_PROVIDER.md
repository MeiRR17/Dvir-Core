# Host evidence capture — phase 13 (partial)

The authorized ChatGPT host can search public merchant sources and collect evidence, but its built-in search is not a Node API. The read-only captured-provider.mjs bridge implements the existing runResearch provider contract without pretending to have a live retailer API.

Workflow:
1. Run the need-first gate before searching. Use only public product constraints, never personal information.
2. Use an authorized search tool or browser to find listings. Verify exact variant, destination, quantity, seller, availability, and observation timestamps. A search snippet is discovery only, not a checkout or seller-trust record.
3. Assemble evidence entries using the existing OFFERS, SELLER_TRUST, LANDED_COST and MARKET_COMPARISON contracts. Never fill unknown values with zero or fabricate proof. If exact variant cannot be mapped, keep the result outside the evidence registry for further research.
4. Construct createCapturedProvider({id, captures}) and pass it in runResearch providers. Each capture contains request (query, variantKey, destination, currency, quantity), capability, status ("ok" or "unavailable"), and entries. The same public request must not be registered twice. A successful empty capture is distinct from an unavailable or missing capture. Source currency may differ from requested comparison currency; the existing landed-cost gate handles FX.
5. Existing comparison gates still decide eligibility; the bridge only transports evidence. It does not verify source truth, fetch pages, refresh timestamps, start schedules, or purchase. Authorization and privacy are the collector's responsibility.

Validation: node --test captured-provider.test.mjs and node --test *.test.mjs from skills/shopping. Fixtures are synthetic. A host-side search smoke check is not an end-to-end retailer adapter test. Live direct AliExpress access, host/plugin runtime wiring, native target tests and private storage remain unverified. Do not merge main without approval.
