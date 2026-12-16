# Research specification alignment

This review reconciles the implemented checkout with the maintained [research specification](../../research/RESEARCH_SPECIFICATION.md). The design and the supporting Phase 08 verifier have separate verification scopes.

| Design area | Reconciliation |
| --- | --- |
| Agent roles | Three specialized agents for evidence, generation and validation, with deterministic Python orchestration. The orchestrator owns permissions, limits and termination. Roles may use one model with different contexts. |
| Independent extraction and alignment | Extract requirements independently from each pinned revision under one policy. Align stable semantic IDs before auditing. Four evolution classes and five coverage states are explicit. Confirmed non-applicable → deficient is newly introduced, unknown → deficient has uncertain origin, and retired obligations require obsolete-claim inspection. |
| Repair and validation | Four additional adaptive tool calls per repair target shared by investigation and validation, two repairs after initial generation, up to three validation passes, and separate token/time budgets. Mandatory failure or uncertainty prevents acceptance. Conclusive deterministic evidence takes precedence. |
| Outcome metrics | Define RC, VFC, ETR, UCP and UR denominators and count unsupported or unknown claims appropriately. UR is the unknown factual claim rate. |
| Benchmark design | Twenty licensed Python repositories, three fixed revision pairs each, five of each of four repository types. Compare B1 full generation, B2 change-based repair, B3 single-version auditing and DeltaRAG. Two independent annotators, a third adjudicator, separate extraction agreement, raw label agreement and Cohen's kappa. |
| Hypotheses and statistics | RC is primary and DeltaRAG vs B3 is the primary contrast. Record H1–H5, repository-level paired differences, two-sided H1 test, 95% confidence intervals and paired effect size, Holm correction for H2–H3, and exploratory H4–H5. Illustrative numbers are planning examples. |
| Implementation and research status | ChromaDB was a historical storage foundation. Phase 07 results remain attributed to their original tests. The inspected checkout uses request-local indexes and includes existing Phase 08 claim verification. VDRD and the benchmark remain proposed. |

The extraction taxonomy and equivalence rubric, repository and pair membership, missing-run policy, practical thresholds, robustness analysis and model/seed choices still need preregistration. Preserve the historical localization and verification protocol with its own B1–B4/D1–D4 meanings. The updated specification uses the proposed experimental configuration names, with B0 separately identified as a deterministic localization baseline. [Updated specification](../../research/RESEARCH_SPECIFICATION.md) · [Historical protocol](../../../research/methodology/experimental-protocol.md)
