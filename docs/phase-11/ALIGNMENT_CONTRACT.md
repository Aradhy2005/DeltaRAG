# VDRD alignment and API contract

`POST /api/v1/repositories/{repository_id}/analysis/requirements/diff` accepts `base_revision` and `target_revision`, optional `policy_version` (only `0.1.0`), and optional `max_records` (default 100, range 1–400). The existing repository authorization, Git ref validation, bounded immutable reads and error conventions apply. An unsupported policy returns 422. The result includes repository ID, version and policy fingerprint, the pinned commits and extraction summaries and diagnostics, full counts, a sorted record preview and the omitted-record count.

Each comparison record carries `RESOLVED` or `UNRESOLVED`. A resolved row has exactly one evolution class. An unresolved row has a reason and a null evolution. The two sides retain their stated applicability or `ABSENT`/`AMBIGUOUS` state, all associated requirement records, and any separately confirmed absence and its supporting manifest citation. Expected facts and revision-local evidence come through those requirement records. Changed components identify fact membership, constraints, targets or extras.

## Identity and policy

Stable IDs align by exact string match. Each ID maps to a list so duplicates remain visible. The policy rule registry checks the rule identifier, category and information contract before aligning a candidate. Differing scopes remain distinct. A rename can appear as a removal and an addition if the respective scopes prove absence. The response explicitly states that rename alignment was not applied. No spelling, embedding or string-similarity heuristic is used.

Both extractor calls use policy 0.1.0 in the same process. The comparator checks snapshot versions, requirement versions and caller-supplied fingerprints against its supported fingerprint. That fingerprint is SHA-256 of the sorted policy rule IDs, categories, information contracts, absence flags, policy version and the declared Phase 09 fact/identity format. Policy version discipline still applies when modifying extraction or normalization semantics. This fingerprint identifies a registry contract and is independent of evidence SHA or generation time. See [Phase 10 policy compatibility](../phase-10/REQUIREMENT_POLICY.md#compatibility).

## Absence

Supported CLI and dependency scopes can certify absence. A uniquely applicable, evidenced, valid project-manifest identity is required. Diagnostics for the relevant category, conflicting records, duplicates, and unknown sibling requirements block absence for that category. A snapshot reported incomplete without explanatory diagnostics cannot certify absence. Diagnostics confined to other categories do not automatically block the relevant category. An explicit non-applicable observation also needs evidence. For other policies, missing records are unconfirmed. Closed discovery refers to the Phase 09 supported declaration scope and says nothing about dynamic or unsupported formats outside it.

## Facts

Top-level expected facts are keyed by scope and name and treated as unordered. Dependency names and extras use the extractor’s case and separator normalization. Extras are a set. CLI names, targets, and configuration key names retain exact case and spelling. An evidence-only move does not modify a fact. Repeated expected fact keys are treated as ambiguous. Changes in membership are explicit.

Version comparison reuses the extractor’s supported numeric constraint grammar. Identical normalized conjunctions agree. A pair of single comparisons with the same supported operator and no wildcard can compare numeric release boundaries, including trailing zero equivalence. Differently expressed complex constraints and unsupported forms are unresolved when equivalence cannot be established. A declared constraint and a missing one are different supported facts. No package solver or claim about installation behavior is involved.

The typed field helper preserves scalar types, sorts object keys and preserves array order. It does not silently treat arbitrary lists as sets. Policy 0.1.0 emits typed fact records with string or null fields and declared extras. Example configuration facts identify keys, not values. General structured configuration extraction remains outside this policy.

[Verified requests and examples](TEST_RESULTS.md)
