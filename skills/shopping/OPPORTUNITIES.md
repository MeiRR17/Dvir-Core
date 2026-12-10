# Opportunity discovery (v1.4)

The opportunity engine ranks recurring problems before any retail search. It consumes authorized private inventory and structured hypotheses; no personal records are included in this repository.

Each record provides capability, domain, friction, currentSolution, evidence (confirmed or hypothesis), noPurchaseAlternative (solves, partial, insufficient, unknown), prerequisites, incrementalBenefitConfirmed, usesPerWeek, minutesSavedPerUse and impact (0–5). Missing quantitative inputs are null. Use confirmed inputs or clearly labeled user-approved estimates; do not invent numbers or claim a hypothesis is confirmed. Non-time benefits may use a confirmed zero minutes saved plus a nonzero impact. Impact: 0 none, 1 minor, 3 recurring meaningful friction, 5 major recurring impact.

Priority = round(60 × min(weekly minutes saved / 120, 1) + 40 × impact / 5). This is a configurable-in-future heuristic, not evidence of ROI. It does not authorize spending. A confirmed no-purchase solution beats a retail search. Inventory exclusions and missing prerequisites are hard gates. Unknowns remain conditional. Duplicate capability conflicts are flagged rather than promoted; results can be empty. The engine outputs research, conditional, noPurchase and excluded buckets. Research means permission to investigate, not recommendation to buy. No automated inference from private conversations or monitoring is implemented.

Run `node --test inventory.test.mjs feedback.test.mjs opportunities.test.mjs`. Use the JS API `rankOpportunities(inventory, opportunities, limit)`; no CLI or provider integration is added in this phase.
