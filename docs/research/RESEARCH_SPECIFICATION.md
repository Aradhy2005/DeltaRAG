# DeltaRAG research specification

**Official title** — DeltaRAG: A Change-Aware Multi-Agent Framework for Automated Software Documentation Generation and Maintenance\
The maintained research design is described below. [Design alignment](../audit/phase-07b/RESEARCH_SPEC_ALIGNMENT.md)

## Scope and research contribution

Investigate how to generate missing documentation and make targeted repairs to incomplete or outdated README and repository-level Markdown for Python repositories. Repairs must be grounded in pinned repository evidence and preserve unaffected valid content. The proposed primary contribution is **Version-Aware Documentation Requirement Differencing (VDRD)**. Its effectiveness remains a research hypothesis.

## Proposed system

1. Pin the base and target Git snapshots. Build structured Git and Python AST records, ingest versioned Markdown, and identify bounded source/configuration evidence. BM25, MiniLM, cosine similarity and RRF can retrieve relevant evidence.
2. Independently derive documentation requirements from each revision with the same frozen, versioned policy. Existing README prose may be inspected subsequently for coverage. Derivation must work when it is absent.
3. Align requirements across snapshots and classify evolution. Audit the applicable documentation at each revision, then derive the temporal deficiency state from alignment, coverage and provenance.
4. Plan targeted repairs or new documentation. Preserve unaffected valid sections, mark conflicts and uncertainty, and verify any obsolete claim before scheduling deletion. Generate complete draft Markdown and a validation report in an output location separate from the target Git checkout.
5. A deterministic Python orchestrator coordinates three specialized AI agents. The Evidence Investigation Agent answers bounded evidence gaps. The Documentation Generation Agent drafts from approved facts and a repair plan. The Documentation Validation Agent independently judges factual support, coverage and preservation. Deterministic validation checks citation identity and source content, protected spans, output scope and budgets. Semantic validation assesses meaning and applicability independently of generation.

The proposed limits are four additional adaptive calls per repair target shared by investigation and validation, two repair iterations after initial generation, and at most three validation passes. Configure separate time and token budgets and account for attempts at the orchestrator boundary. Agent tools are read-only with respect to the source repository. The workflow publishes drafts for developer review and performs no automatic commit or push. A failed mandatory check yields FAIL. Otherwise an unknown or incomplete mandatory check prevents PASS. Conclusive deterministic evidence takes precedence. Stop at repeated failure, exhausted budgets or insufficient evidence, and flag unresolved items for review.

## Requirement representation and temporal decisions

| Field | Proposed contract |
| --- | --- |
| Stable ID | Semantic requirement identity derived from a versioned rule and scope. Record the revision-specific observation separately. Keep identity stable across expected-value changes where correspondence is reliable. |
| Category and required information | The obligation and the information a developer needs. Freeze the initial taxonomy and its eligibility rules before evaluation. |
| Normalized expected fact | Machine-comparable fact with units, arguments, scope and conditions where relevant. Keep the original evidence citation. |
| Applicability | Applicable, confirmed not applicable, or unknown with reason. Extraction failures, unsupported formats, conflicts and budgets produce unknown. |
| Provenance | Authorized repository, immutable SHA, tracked path, exact coordinates and evidence or content identity. |

Evolution classes are **added**, **removed**, **modified** and **unchanged**. Preserve ambiguous alignments as uncertain and record split, merge or identity conflicts explicitly. A modified expected fact establishes an evolution event. A coverage decision is required to establish a documentation defect.

Audit coverage independently at both revisions as **satisfied**, **missing**, **incorrect**, **confirmed not applicable** or **unknown**. A confirmed absence requires adequate inspected scope. A failed or limited read is unknown. A known missing or incorrect state is a deficiency. Deficiency at both revisions is persistent, satisfied or confirmed not applicable to deficient is newly introduced, deficient to satisfied is resolved, and satisfied at both is satisfied. Confirmed non-applicability at base identifies the new-obligation case. A removed requirement is retired and requires obsolete-claim inspection. Unknown base coverage with a known target deficiency leaves its origin uncertain. Unknown target coverage, applicability or alignment requires review. The comparison establishes states at the pinned endpoints. Continuous duration and exact onset are outside that evidence.

## Benchmark and comparison

The proposed public benchmark is 20 appropriately licensed Python repositories, with five libraries/packages, five CLI applications, five web applications/APIs, and five utilities/developer tools. Use three pinned revision pairs per repository for 60 pairs. Record repository identity, commit IDs, eligibility, provenance and license. Pre-register pair selection, adjudication, and treatment of unsupported or missing data. Where feasible, split by repository or fork family. Keep related changes and future fixes out of a system's inputs.

| Configuration | Research protocol |
| --- | --- |
| B1 | Full documentation regeneration. |
| B2 | Change-driven repair. |
| B3 | Single-version requirement auditing. |
| DeltaRAG | VDRD-based dual-version requirement auditing and repair. |
| B0 v1.0.0 | Existing deterministic impact-ranking baseline. Report separately for candidate localization. |

The **primary contrast** is DeltaRAG versus B3. The **primary outcome** is independently assessed Requirement Coverage. The proposed ratios below are expressed as percentages. A zero denominator is **N/A**. Report uncertainty and abstentions explicitly, and prespecify handling of missing outputs and failures.

| Metric | Numerator / denominator |
| --- | --- |
| Requirement Coverage (RC) | Correctly satisfied applicable requirements / independently adjudicated applicable reference requirements |
| Verified Factual Correctness (VFC) | Supported atomic factual claims / all evaluated atomic factual claims. Unknown and contradicted claims receive zero support credit. |
| Evidence Traceability (ETR) | Claims with valid supporting evidence / eligible claims requiring evidence. Check revision, location and evidential support. |
| Content Preservation (UCP) | Preserved valid unaffected units / independently identified valid unaffected units |
| Unknown claim rate (UR) | Unknown factual claims / all evaluated atomic factual claims |

Also measure deficiency precision, recall and macro F1 over prespecified classes, and compute evidence Recall@K against independently labeled relevant evidence. Report temporal classification for systems with that capability. Record latency, input and output tokens, model invocations, tool calls and repair iterations.

| Hypothesis | Proposed comparison |
| --- | --- |
| H1, primary | VDRD improves RC versus B3. |
| H2, secondary | VDRD improves VFC versus B3. |
| H3, secondary | VDRD improves UCP versus B3. |
| H4, exploratory | Hybrid improves evidence Recall@K over BM25-only and dense-only retrieval. |
| H5, exploratory | Specialized multi-agent generation improves RC versus a single tool-using agent. |

Two independent reviewers derive requirements and labels at both revisions without system outputs. Assess extraction agreement separately from aligned-label agreement, report raw agreement and Cohen's kappa, and use a third reviewer for adjudication. Keep labels and later fixes out of system inputs. Blind candidate assessments where practical. Freeze comparable extraction policy, retrieval, model, prompts, validation and budgets where applicable. Use separate repositories to pilot the rubric. The design proposes preselected exploratory ablations on one pair per repository if resources permit.

For H1, compute the mean of three within-pair RC differences for each repository. Analyze the 20 repository-level differences using a two-sided paired t-test at α = .05 subject to assumptions. Report mean difference in percentage points, 95% confidence interval and paired effect size d_z. Prespecify a robust sensitivity analysis and treatment of missing pairs. Use Holm correction for two-sided H2–H3 tests. Report H4–H5 separately as exploratory comparisons on the preselected subset. Preserve negative and inconclusive results. The deck's sensitivity and effort examples are planning calculations.

## Relationship to the checkout

The current checkout supplies Git and AST evidence, Markdown ingestion, request-local retrieval indexes, B0 and the existing Phase 08 bounded temporal verifier for documentary claims. The live application uses in-memory indexing, and the ChromaDB prototype remains in Git history. A claim starts from existing documentation. An independent VDRD requirement starts from source/config evidence and can exist without documentation. Requirement derivation, alignment, coverage, targeted draft generation, three-agent orchestration and the benchmark remain proposed. The B1–B4/D1–D4 labels in the earlier localization and verification protocol denote different experiments. Preserve historical results under their original protocol names and attach a protocol identifier to future runs. [Earlier protocol](../../research/methodology/experimental-protocol.md) · [Phase 07A traceability](../audit/phase-07a/RESEARCH_TRACEABILITY_MATRIX.md)
