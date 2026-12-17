# Research traceability matrix

The original matrix follows the Phase 07A audit scope and baseline names. Its statuses capture that audit. The Phase 08 update identifies newly verified capabilities without changing the original findings. [Phase 07A test verification](TEST_VERIFICATION.md) · [Research specification](../../research/RESEARCH_SPECIFICATION.md)

| Objective | Required capability | Status | Current evidence | Extension and verification |
| --- | --- | --- | --- | --- |
| O1 | Pin base and target and preserve independent evidence | Implemented and verified historically | `RepositoryService.open`, `resolve_revision` and `snapshot_files`. Historical Git/retrieval suites exercised pinned and dirty-worktree isolation. | Reuse immutable reads, typed limits and path allowlist. Include both snapshot identities and policy version in every run. |
| O1 | Python source fact extraction | Implemented and verified historically | `parse_python`, `extract_symbols`, `StructuredChange`, and committed excerpts. Signal is syntax-level. | Expose a bounded per-revision fact surface. Preserve applicability, scope and exact citations. Prove results are independent of the previous revision and README content. |
| O1 | Derive requirements from code/configuration without README input | Partially implemented | `classify_file` recognizes config files and Git reads tracked bytes. `VerificationCalls.extract` instead starts from existing Markdown quotes. | Define a fixed requirement schema and deterministic policy with a small typed config parser and ambiguity/unsupported outcomes. Test absent Markdown and malformed/conflicting config. |
| O2 | Stable IDs and added/removed/modified/unchanged VDRD alignment | Not implemented | `compare_symbols` aligns Python syntax. `align_claim` aligns exact or narrow numeric edits in existing documentation. Their objects and identity rules are different from requirements. | Add stable scoped requirement identity and separate revision observations. Validate collision, rename, ambiguity, and order independence. |
| O2 | Coverage states and temporal deficiencies, including retirement | Partially implemented | `contradiction_verifier.classify` maps per-claim decisions and marks synchronized claims. There is no requirement-universe comparison, missing coverage or obsolete-claim ledger. | Add separate evolution and coverage states with explicit uncertain origin, retirement inspection and no automatic deletion. |
| O3 | Evidence retrieval and revisit bounded source | Partially implemented | `PreparedCorpus`, `BM25Index`, MiniLM, cosine, RRF and `source_bundle` are reusable. Retrieval is a relevance layer. The two genuine MiniLM passes are historical. | Make evidence lookup requirement-directed, log limits and provenance, retain retrieval misses and test the unsupported case. |
| O3 | Requirement-directed plan, complete draft files, preservation | Not implemented | Current services return associations and claim verification reports. | Introduce section-safe planning, candidate edit operations and complete Markdown draft plus review manifest outside analyzed roots. Check protected spans and stale/unknown claims. |
| O3 | Evidence Investigation, Generation and Validation agents with deterministic orchestration | Not implemented | `VerificationService` is a deterministic claim pipeline, and `OllamaProvider` has a local readiness gate. | Introduce the three distinct agents with typed boundaries, one shared four-call adaptive budget per repair target, token/time budgets, two repair iterations and three validation passes. Prove no analyzed source writes. |
| O4 | Citation validity and independent semantic judgments | Partially implemented | `PinnedEvidence.validate` and `validate_decision` mechanically re-check exact spans and cited snapshot roles. Scripted A–J tests exercised decisions. Genuine Ollama inference remains unverified. | Reuse exact citation checks, add artifact-wide factual and coverage checks plus independent validation of edits and preservation. A runnable approved provider is required for live semantic validation. |
| O4 | Independent draft correctness, coverage and preservation as a validation gate | Not implemented | No generated draft exists to compare. | Test protected-content identity, requirement coverage, wrong and fabricated facts, evidence gaps and validation budget exhaustion. Report uncertainty and require developer review. |
| O5 | Synthetic controls and reproducibility inputs | Implemented and verified historically | Phase 02, 05 and 08 synthetic fixture source, pinned commit pairs, historical B0 and Q0–Q3 records, local test suite and CI definition. | Keep old results immutable, with protocol version and environment. Re-run bounded checks on an approved runtime before changes. |
| O5 | Public benchmark, independent Requirement Coverage and paired outcomes | Requires research validation | No 20-repository/60-pair corpus, independent annotations, registered comparison or benchmark scores are evidenced in the inspected source/workspace. | Curate four strata, freeze protocol and labels, compare DeltaRAG versus B3 at repository level, and report uncertainty and all failed or N/A outcomes. |

## Decision and risks

- **Reuse** scoped Git/AST reads, existing provenance contracts, Markdown parsing, retrieval and B0 as a separate localization control. Use claim verification as an optional evidence component.
- **Keep labels separate.** The earlier experimental protocol calls BM25 plus an LLM “B1” and dense RAG “B3”. The supplied specification uses full regeneration and single-version auditing for those labels. Use a protocol ID and explicit variant names in future manifests so the results cannot be merged by label alone.
- **Validate unknowns.** A successful read with no applicable requirement, a failed read, a missing candidate, and a missing documented obligation lead to different states.
- **Treat environment limits as measurement scope.** The local Windows verification and historical Linux model results do not by themselves establish cross-platform support or real-world generation quality.

[Architecture baseline](ARCHITECTURE_BASELINE.md) · [Revised roadmap](REVISED_DEVELOPMENT_ROADMAP.md)

## Phase 08 verification update

| Objective | Verified capability | Boundary |
| --- | --- | --- |
| O1 | The selected-claim API verifies supported static assertions against two pinned snapshots with independent source locations and detected file-rename handling. | The caller supplies the typed assertion. Extraction of documentation requirements and applicability remains proposed. |
| O2 | Unit tests exercise all nine transitions across `SUPPORTED`, `CONTRADICTED` and `UNKNOWN`. Synthetic Git tests cover newly contradicted claims, a retained claim after file rename and uncertainty after file removal. | These transitions describe support for a selected claim. Requirement identity alignment, deficiency transitions and coverage of absent obligations remain proposed. |
| O3 | A provider-disabled request evaluates a typed claim through bounded Git tree/blob reads without a model call. | Model-independent verification covers the six static assertion categories in the contract. Arbitrary prose and runtime behavior require other evidence. |
| O4 | Typed normalized evidence carries repository, commit, relative path, locator and result. Legacy validation rechecks exact spans and revision roles. | Semantic model judgments and independent document-level coverage or preservation checks are outside these synthetic verification results. |
| O5 | Deterministic checks run on local synthetic repositories with no model weights. | No real-world accuracy, independent coverage score or VDRD benchmark result was measured. |

[Phase 08 contract](../../phase-08/VERIFICATION_CONTRACT.md) · [Phase 08 verification results](../../phase-08/TEST_RESULTS.md)

## Phase 09 requirement extraction

| Objective | Phase 09 evidence and boundary |
| --- | --- |
| O1 | Policy 0.1.0 independently derives typed requirements from pinned Git metadata and source evidence. Tests cover README independence, applicability, stable identities and provenance on synthetic fixtures. Broader policy validity remains open. |
| O2 | Stable scoped IDs are available as future alignment inputs. VDRD alignment, evolution and deficiency differencing remain proposed. |
| O3 | Multi-agent drafting and repair remain proposed. |
| O4 | Independent requirement coverage, document quality and preservation validation remain proposed. |
| O5 | The independently adjudicated 20-repository and 60-revision-pair experiment with four comparative configurations remains pending. Synthetic observations are engineering evidence. |

[Phase 09 implementation and scope](../../phase-09/IMPLEMENTATION_REPORT.md)

## Phase 10 policy and independent annotation

| Objective | Phase 10 evidence and boundary |
| --- | --- |
| O1 | Six rules now have explicit evidence, exclusions, applicability, identity and audience criteria. The implemented policy remains 0.1.0. |
| O2 | Human alignment is offline and restricted to two reviewers of one revision. Cross-revision requirement and deficiency differencing remains Phase 11 work. |
| O3 | Annotation artifacts remain isolated from generation and retrieval. Agent orchestration and generation remain proposed. |
| O4 | Citation validation checks pinned source coordinates. Human adjudication and independent document-level quality assessment remain pending. |
| O5 | Synthetic packets exercise alignment and agreement tooling. The planned 20 repositories, 60 pairs and 240 comparative outputs remain unevaluated. |

[Phase 10 report](../../phase-10/IMPLEMENTATION_REPORT.md)

## Phase 11 requirement evolution

O2 now has deterministic, exact-ID cross-revision comparison with compatible policies, four mutually exclusive evolution classes, explicit uncertainty and independently pinned evidence. Documentation coverage, temporal deficiency classification, O3 generation, O4 independent quality assessment and O5 empirical comparison remain pending. The synthetic Git demonstration and pure benchmark verify behavior and resource use within their measured scopes. [Phase 11 report](../../phase-11/IMPLEMENTATION_REPORT.md)
