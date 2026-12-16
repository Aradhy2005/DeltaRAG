# Revised development roadmap

This is a proposal for later approval. The checkout already has working-tree code and a report labeled Phase 08 for temporal **claim** verification. The next proposed research phase is **Phase 08: independent requirements and VDRD**, distinguished from that earlier work in planning and output metadata. Keep existing public APIs and historical results intact.

## Proposed Phase 08 scope

| Order | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 1 | Versioned requirement/evidence contract and initial extraction policy | One structured record contains stable scoped ID, category, required information, normalized expected fact, applicability, policy version and exact pinned evidence. Define unsupported, missing, conflicting and unscanned outcomes explicitly. A change in expected value retains identity when scope is unchanged and reliable. |
| 2 | Independent deterministic extraction from pinned Python and selected config | Run the same frozen policy on base and target independently, with stable ordering and explicit budgets. A fixture with no README still derives the applicable obligations. README text, held-out labels and the other revision cannot change a single-version extraction. Test literal/config precedence, unsupported/dynamic input and provenance replay. |
| 3 | Pure VDRD alignment and deterministic temporal vocabulary | Emit added, removed, modified and unchanged for confident alignment. Record uncertainty and reason on ambiguous correspondence. Test renames, collisions, representation changes and ordering. Keep alignment distinct from documentation coverage. A modified requirement alone generates no defect. |
| 4 | Minimal read-only coverage checkpoint | Implement or prototype coverage over exact requirements and pinned Markdown with satisfied, missing, incorrect, confirmed not applicable and unknown. Demonstrate persistent, newly introduced, resolved and satisfied states plus retired-obsolete-claim and uncertain origin paths. Extraction failures become unknown, and retired obligations require obsolete-claim inspection. Include a synchronized change fixture that remains satisfied. |
| 5 | Reproducibility and regressions | Keep B0 and Phase 07 endpoint contracts. Publish an approved-runtime test report, fixture evidence for all alignment states, policy ID, snapshots, match decisions and resource limits. Record a source manifest and machine-readable outputs against an identifiable revision. Include absence of target writes and explicit incomplete processing. |

Suggested initial evidence sources are Python package metadata, scripts/CLI declarations, and well-defined keys in supported configuration formats. Freeze a small taxonomy with independently reviewable rules before expanding to inferred behavior. Use existing Git, AST, ingestion and evidence validation components. Keep this phase focused on the requirement kernel and audit output. Any new public route or storage design needs its own approved scope.

## Later increments and gates

1. **Repair planner and drafts.** Select only supported deficient targets. Generate complete draft Markdown with section ownership, exact protected-spans policy, patch/draft provenance and an external output directory. Add missing-document cases and validate obsolete-claim checks before removing text.
2. **Three roles and bounded orchestration.** Introduce Evidence Investigation, Documentation Generation and Documentation Validation behind a deterministic controller. Enforce a shared limit of four additional adaptive reads per repair target across investigation and validation, two repairs after initial generation and three validation passes. Separate time and token budgets, report attempts and escalate uncertainty. Repository tools provide authorized pinned reads and block direct source edits, commits and pushes.
3. **Independent deterministic and semantic validation.** Re-resolve exact Git citations, validate output scope and protected changes, and measure independent factual and requirement coverage. Exercise genuine configured local inference, evidence conflicts and budget exhaustion. Keep scripted/model outcomes labeled.
4. **Public benchmark and independent review.** Freeze suitable licenses, 20 stratified repositories, three pairs each, independent reference annotations, N/A denominators and prompt/budget policy. Compare DeltaRAG and single-version B3 in repository-level paired analysis. Preserve prior B0 and Q0–Q3 engineering evidence under their original method names. Publish failures and uncertainty before drawing a research conclusion.

## Cross-cutting prerequisites

- Confirm the research design before evaluation. Freeze applicability and VFC, ETR, UCP and UR definitions before formal evaluation.
- Establish an approved Linux or WSL environment for repeatable real MiniLM tests and coverage, and an explicitly prepared local generative model for later semantic stages. Preserve Windows policy and existing dependencies during the audit.
- The currently untracked implementation cannot be reproduced from `HEAD`. Future approved version-control work should make the agreed source baseline and environment identifiable.

[Research specification](../../research/RESEARCH_SPECIFICATION.md) · [Traceability](RESEARCH_TRACEABILITY_MATRIX.md) · [Audit](CODEBASE_AUDIT.md)
