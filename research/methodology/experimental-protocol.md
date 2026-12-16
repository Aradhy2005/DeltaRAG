# Experimental protocol

## Cases and labels

The unit of evaluation is a base/head commit pair with a fixed universe of eligible documentation files at head. Label documents for whether they contain a code-induced inconsistency and record claim-level evidence spans at base and head. Include unchanged, corrected in the same change, and pre-existing inconsistency cases so evaluation captures false alarms. Record ambiguous and unassessed cases separately. Obtain independent labels from two reviewers, report agreement, and adjudicate disagreements before scoring. Record repository URLs, immutable commit IDs, licenses, selection criteria, and exclusions.

Split by repository or fork family where feasible. For within-repository splits, keep related changes and cherry-picks together and split chronologically. Freeze the test set and tune prompts, thresholds, retrieval parameters, and exploration policies on development cases only.

## Historical snapshot controls

Build each case's documentation index from its exact head tree. Permit base code and base documentation reads for temporal comparison and citation. Deny access to later commits, current branch states, future discussions or fixes, evaluation labels and external web search from the system under test. Use a cache scoped to repository, commit, content hash and index configuration. Prevent caches, traces and prompts from carrying later-case evidence into earlier cases. A later fix can inform annotation if recorded in label provenance and kept out of system inputs. Record provider versions and known training cutoffs and discuss remaining model pretraining leakage.

## Planned variants

| Variant | Intervention |
| --- | --- |
| B0 | Deterministic identifier and reference matching using the implemented [B0 v1.0.0 endpoint and rules](../../docs/algorithms.md#implemented-b0-deterministic-baseline). |
| B1 | BM25 retrieval with LLM verification. |
| B2 | Direct LLM with bounded documentation context selected by a fixed ordering. |
| B3 | Conventional semantic RAG, using dense retrieval with an unstructured change query. |
| B4 | Hybrid RAG with unstructured change queries. |
| D1 | Structured change-aware hybrid RAG. |
| D2 | D1 with temporal contradiction verification. |
| D3 | D2 with always-on agentic exploration. |
| D4 | D2 with selective agentic exploration triggered by insufficient evidence. |

Use the same case manifests, target documents and LLM model/version where applicable. Freeze context size, candidate cutoffs and decoding settings and share corresponding settings across ablations. Give D3 and D4 the same per-investigation step, time, token and cost caps. Preserve the gate decision and its rationale in D4 traces. Log seeds when supported, record replicas for stochastic variants, and record provider failures and timeouts separately. Attribute each comparison to the changed intervention and document deviations.

For B0, record the method version and effective analysis, ingestion, chunking, and matching limits. Rank candidates using the B0 ordering and project them to unique head documents for document-level localization metrics. Record incomplete processing separately from no supported reference. Score the optional literal and removed-symbol findings as a separate output. The demonstration repositories exercise implementation behavior. Benchmark measurements require the labeled evaluation cases.

## Measures and reporting

Phase 06 supplies [independent retrieval modes](../../docs/algorithms.md#implemented-version-aware-retrieval) for future B1, B3, B4 and D1 evaluations. The complete variants still require their corresponding query and verification stages. Freeze the literal query, pinned commit, corpus and chunking, tokenizer versions, BM25 parameters, model and revision, token limit and subdivision, RRF constant, rank cutoffs and model cache state before evaluating. Project chunk results to unique documents for document-level comparisons and record ingestion, index and HTTP preview completeness separately. Report genuine provider failures without substituting another ranking. Separate cold model initialization from indexing and search latency.

Phase 07 defines Q0 as raw delta with BM25, Q1 as raw delta with cosine, Q2 as raw delta with RRF, and Q3 as structured delta with RRF. A controlled Q2/Q3 comparison fixes the pinned pair, query limits, retrieval configuration, model and corpus, and candidate limits. Use one combined query per observed eligible change in both arms. Record actual query lengths, text and identities, omitted fields, changes lacking aligned hunks, and the tested cohort. Report incomplete runs and missing raw evidence separately. The synthetic demonstration checks the pipeline and includes competing distractors. Formal efficacy claims require the labeled split and frozen settings above. Q0–Q3 exercise the retrieval stage of the planned variants.

Phase 08 makes head-only and temporal verification independently selectable. Use B1 for raw-delta BM25, B3 for raw-delta cosine, B4 for raw-delta hybrid, and D1 for structured hybrid with head-only verification. D2 adds temporal verification to the same structured hybrid configuration. These configurations require genuine-model execution before reporting experimental outcomes. B2 remains pending. Freeze the model manifest digest, prompt hashes, temperature, corpus, candidate depth, alignment policy and call limits. Count missing retrieved candidates separately from uncertain or failed verifications. Analyze explicit oracle selections separately from end-to-end retrieval. Mechanical citation validity is a separate measure from semantic correctness. The larger Phase 07 Q3 fixture's missed authentication target remains a retrieval miss for the specific token-expiry change.

| Measure | Definition |
| --- | --- |
| Precision, recall and F1-score | Score positive impact calls over labeled case-document pairs. Report micro and macro aggregates and count abstained positives as missed in overall recall. |
| Retrieval Recall@K | Fraction of relevant documents retrieved in the first K unique documents per case with labeled positives. Predefine K and report how no-positive cases are handled. |
| Mean Reciprocal Rank | Mean reciprocal rank of the first labeled relevant document among cases with positives, with zero for an unretrieved positive. |
| Evidence correctness | Fraction of auditable emitted claims with accurately located citations and evidence supporting the finding. Score source validity and support separately and report how many claims carry evidence. |
| False-positive rate | False-positive calls divided by all labeled negative case-document pairs. Report the denominator and the number of abstentions. |
| Abstention coverage | Report the fraction of eligible labeled pairs with explicit decisions and its complement, the abstention rate. Also report accuracy metrics on decided pairs. |
| Latency | Wall-clock time per case, with median and 95th percentile, plus separate index preparation time. |
| Token usage | Input and output tokens per case including exploration and retries. Report separate counters for embedding usage where applicable. |
| Computational cost | Record provider charges using dated price snapshots and report local CPU/GPU runtime and hardware separately. |

Publish aggregate and per-repository outcomes, counts and uncertainty intervals. Use paired comparisons on common cases and account for repository grouping where sample size permits. Preserve manifests, variant parameters, prompts, package versions, model identifiers, code revision and scripts sufficient to reproduce the runs. Identify metrics that do not apply to a variant and report failures and omitted data explicitly.
