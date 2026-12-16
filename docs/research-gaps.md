# Research gaps

- Establish a related-work search covering software documentation drift, repository-level change impact, temporal reasoning, evidence attribution, and budgeted tool use. Record inclusion criteria and dates in the literature workspace before making novelty claims.
- Collect a licensed benchmark of historical base/head pairs with independently reviewed labels and evidence. Measure annotation agreement and document ambiguity. The historical sample files described in the [audit](repository-audit.md) can inform fixtures.
- Test whether improvements come from structured queries, temporal verification, or exploration under controlled conditions. A relevant passage alone is insufficient evidence of a documentation inconsistency.
- Evaluate selective exploration against both fixed retrieval and always-on exploration. Report conditions where the additional context helps, where it hurts, and how budgets and abstention affect coverage and cost.
- Quantify leakage risk from model pretraining, repository split overlap, and future-derived labels. Report threats to validity separately from the measured outcomes.
