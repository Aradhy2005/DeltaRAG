# Phase 07A codebase audit

**Audit date** — 15 December 2026, Asia/Calcutta\
**Workspace** — `.`\
**Scope** — Current implementation, existing evidence and tooling, and alignment with the supplied VDRD research specification.

## Executive summary

DeltaRAG already has a working-tree backend for Git snapshots, Markdown ingestion, Python AST diffs, deterministic B0 localization, hybrid retrieval and optional temporal verification of claims found in documentation. The current checkout includes code and a report labeled Phase 08 even though the Phase 07A brief lists milestones through Phase 07. This audit did not roll back or extend either line of work. The implementation supplies strong building blocks. It does not yet derive documentation obligations independently, implement VDRD, audit requirement coverage, generate or repair Markdown, or orchestrate three agents.

This historical audit follows the Phase 07A scope and the supplied research design. Older repository documents describe a distinct documentation-impact protocol and retain their historical meaning. [Research specification](../../research/RESEARCH_SPECIFICATION.md)

## Git state and inventory

| Observation | Value at audit start |
| --- | --- |
| Local branch and HEAD | `main` at `a8f05b4f069b48a0b579d16e7505a1ec781510ed` |
| Local remote-tracking ref | `origin/main` at the same commit, without contacting the remote |
| Tracked paths | One, `README.md`, already modified |
| Untracked non-ignored paths | 116 before creating this audit's seven deliverables |
| Source manifest | 88 Python/build-policy files, raw-byte digest in [metrics](ENGINEERING_METRICS.json) |

The engineering implementation, tests, CI, lockfile, research files and docs are existing untracked work. `HEAD` alone does not identify their contents. Preserve these records when the source baseline is later versioned. The known history includes `830ff25`, `e76c056` and the baseline reset commit `a8f05b4`. The audit issued no fetch, commit, reset, stash or push. Source counts exclude ignored fixtures and model/dependency caches.

The runnable Python package sits under `backend/app/` with `analysis`, `api`, `changes`, `core`, `detection`, `ingestion`, `providers`, `retrieval` and `schemas`. Unit and integration suites live under `backend/tests/` with shared fixture setup in `integration/conftest.py`. The five `scripts/` modules define synthetic fixture builders and demonstration runners. `docs/` documents architecture, history and development. `research/` holds prior protocols, literature, demonstration results and placeholder dataset/results workspaces. The historical local database configuration is outside the publication tree.

## Capability and implementation evidence

| Capability | Current implementation | Boundary and verdict |
| --- | --- | --- |
| Authorized immutable Git access | `RepositoryService.open`, `resolve_revision`, `snapshot_files` and `blob_text` in `backend/app/ingestion/repository_service.py`. `GitClient.read` implements bounded command execution. `ChangeService.compare_pinned` and `parse_patch` recover correspondence and hunks. | Implemented, with historical integration evidence. Audit did not run repository-owned test scripts or the generated demo repositories. |
| Versioned Markdown | `DocumentationService.ingest_pinned`, `parse_markdown` and `chunk_spans`. | UTF-8 `.md`, `.markdown`, and extensionless `README`. Section-aware and fixed-size chunks retain content hashes and source ranges. Binary, unsupported and oversized inputs get explicit outcomes. |
| Python structure and configuration | `SemanticChangeService.analyze_comparison`, `parse_python`, `extract_symbols`, `compare_symbols`. `classify_file` recognizes config metadata and snapshot reads can return approved text blobs. | Python `.py` AST semantics are syntax-level, with unsupported languages reported. There is no semantic extraction policy for configuration requirements or general runtime behavior. |
| Deterministic B0 | `BaselineService.analyze`, `extract_references` and `deterministic_detector.detect`. | Implemented and historically tested. Prior `v1.0.0` rules and rankings remain distinct from VDRD variants. |
| Lexical/dense/hybrid search | `BM25Index.search`, `PreparedCorpus`, `SentenceTransformerProvider.session`, `semantic_scores`, `reciprocal_rank_fusion`. | In-memory request-local scoring. Fresh standalone RRF arithmetic passed. Windows stopped at native imports in fresh BM25 and dense probes. Both genuine MiniLM tests passed in recorded earlier Linux runs. |
| Change-aware analysis | `build_query`, `DeltaRAGService.pin`, `analyze_pinned` and `add_associations`. | Implemented. Historical Q0–Q3 outcomes include the structured hybrid miss. These rank change-document associations and do not audit requirement coverage. |
| Temporal claim verifier | `VerificationService.analyze`, `PinnedEvidence.validate`, `align_claim`, `VerificationCalls.assess`, `validate_decision` and `classify`. | Code exists, including head-only, temporal and oracle paths. Historical A–J engineering checks used a labeled test double. Approved live Ollama inference has no verified result in the repository record. |
| ChromaDB | Historical `830ff25:backend/ingestion/ingest.py` used a `PersistentClient` and added fixed 500-character chunks to a collection. | History-only prototype. Current runtime/optional dependencies and retrieval code contain no ChromaDB connector. Compose pgvector is not wired into current retrieval. |
| VDRD, generation and repair | No corresponding requirement pipeline, repair plan, complete-draft generator, or three-agent orchestration was located. | Proposed. See the research matrix and roadmap. |

[End-to-end execution trace](ARCHITECTURE_BASELINE.md) · [Test evidence](TEST_VERIFICATION.md) · [Traceability](RESEARCH_TRACEABILITY_MATRIX.md)

## Environment, evaluation, and risks

- The manifests constrain CPython to `>=3.12,<3.13`. Runtime uses FastAPI, Pydantic/Pydantic Settings, Markdown-it-py and Uvicorn. The optional embeddings group includes Sentence Transformers, Transformers, Hugging Face Hub and CPU PyTorch. The installed distribution metadata does not attest that native libraries load. The backend workflow defines Ubuntu checks for locked installation, Ruff, strict MyPy and Pytest. Hosted CI run status was not measured. [Dependency manifest](../../../backend/pyproject.toml) · [Lock](../../../backend/uv.lock) · [Workflow](../../../.github/workflows/backend-ci.yml)
- Three synthetic fixture families are defined in source. Phase 02 exercises Git and structural change, Phase 05 covers B0/reference and relevance cases, and Phase 08 supplies A–J claim cases. The Phase 07 runner reuses the first two families. Existing demonstration notes include scores, corpus digests and elapsed observations. No adopted 20-repository data manifest, independent labels, results corpus or controlled public benchmark was identified. [Phase 06 run](../../../research/experiments/phase06-retrieval-demonstration.md) · [Phase 07 run](../../../research/experiments/phase07-change-query-demonstration.md) · [Phase 08 run](../../../research/experiments/phase08-temporal-verification-demonstration.md)
- Existing controls include local repository allowlisting, metadata/path checks, immutable blob reads, bounded Git, typed validation and sanitization, explicit CORS and local-only Ollama configuration. Source excerpts and logs should remain on an approved local host. The API trusts the operator and has no per-user authentication. Filesystem checks cannot provide an atomic defense against a local process replacing a repository between checks and use. Inferred runtime behavior still needs evidence beyond syntactic differences. [Architecture](../../architecture.md)
- Main risks are reproducibility of untracked baseline code, Windows policy blocking native dependencies, a missing authoritative presentation, scope drift between old experimental labels and the VDRD protocol, retrieval misses, incomplete evidence, and a pending real generative provider run. Run on approved Linux or WSL before drawing cross-platform conclusions. Treat synthetic relevance scores as functional evidence. [Revised roadmap](REVISED_DEVELOPMENT_ROADMAP.md)

## Audit boundaries

Phase 07A created only the seven requested audit and research-specification files. No production code, test source, dependency files, credentials, or Git history were changed. Existing docs were read in place. Historical code was read from Git without execution. The automated full-suite and fixture-backed probes requested by this audit were limited by permission and host runtime results documented separately. [Verification log](TEST_VERIFICATION.md)
