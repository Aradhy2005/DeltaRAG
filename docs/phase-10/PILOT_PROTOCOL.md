# Synthetic pilot and evaluation protocol

## Synthetic pilot

The pilot builds one standard Python package with a declared public CLI and no README in either of its two pinned commits. The base includes Python compatibility, a runtime dependency and an optional group. The target changes the Python constraint, adds a conflicting Setuptools constraint and a configuration example, and switches runtime dependency metadata to a dynamic declaration. Only synthetic source is read and repository code is never executed.

Two scripted reviewer packets per revision demonstrate blank template generation, completed packet validation, deterministic serialization, and same-revision explicit alignment. They are test data prepared separately from the extractor output. The extractor is exercised on the same fixture to check policy compatibility and conservative unknown outcomes. Invalid or out-of-range references are tested separately. [Pilot test](../../backend/tests/integration/test_annotation_pilot.py) · [Measured results](TEST_RESULTS.md)

## Agreement statistics

- Discovery compares the union of reviewer-proposed candidates after explicit one-to-one alignment. Report matched and each side's unmatched keys. Jaccard is matched divided by matched plus the two unmatched counts. Empty discovery has a null ratio. This describes candidate overlap and leaves adjudicated eligibility to the reference process.
- Alignment reports same-spelling and differently spelled keys among accepted matches, plus unmatched keys. Ambiguous pairs may remain unmatched and go to adjudication. Alignment is between reviewers within one snapshot. Cross-revision VDRD alignment is outside Phase 10.
- Applicability uses raw agreement and unweighted Cohen's kappa on aligned units only. With counts `n_left(label)`, `n_right(label)` and `n` pairs, chance agreement is the sum of the products of label marginals divided by `n²`. Raw agreement is exact matching labels divided by `n`. Kappa is `(raw - chance) / (1 - chance)`. Report both marginal distributions and pair counts. With zero pairs both rates are null. With perfect chance agreement kappa is null even if raw agreement is one. [Cohen’s original paper](https://journals.sagepub.com/doi/10.1177/001316446002000104)
- Expected fact agreement is exact equality of the normalized string sets on aligned units with the same category and applicable decisions from both reviewers. Report compared and equal counts and their ratio. Do not calculate chance-adjusted agreement for these open-ended values. Category, applicability, priority and comparable fact disagreements remain available for adjudication.

## Future independent benchmark

Preserve the proposed 20 Python repositories across four strata, three pinned revision pairs per repository, 60 pairs, and four primary configurations: B1 full regeneration, B2 change-driven repair, B3 single-version auditing and DeltaRAG VDRD. One run per configuration and pair implies 240 comparative outputs. Two independent reviews per output imply 480 planned output assessments. Reference labeling is a separate prior task. Aggregate the three paired outcome differences within each repository. The proposed primary analysis has 20 repository-level observations.

Before sampling, publish selection and exclusion criteria, license and redistribution handling, and provenance requirements. Pin revisions and license evidence, respect repository and fork-family boundaries, and keep pilots outside the held-out corpus. Freeze policy, rubric, eligibility, sampling, outputs, method variants, models, budgets and statistical analysis before evaluation. Where redistribution is prohibited, preserve allowed identifiers and access instructions without copying restricted content.

Assign two reviewers independently and keep identity mappings and adjudication logs in restricted storage. Build reference labels from pinned inputs before exposing outputs. Blind comparative output review and preserve raw ratings, adjudicated records and exclusion decisions. Store reference labels outside generation and retrieval inputs. Keep future fixes, hidden labels and related holdout artifacts outside model or tool context. Log failures, missing outputs and abstentions by configuration and apply the prespecified denominator rules. Neither an abstention nor a failed run should silently disappear.

This phase runs a synthetic tooling pilot. Independent annotation, benchmark execution and research effect estimates remain pending. [Authoritative research specification](../research/RESEARCH_SPECIFICATION.md)
