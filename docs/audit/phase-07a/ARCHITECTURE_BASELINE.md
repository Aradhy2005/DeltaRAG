# Architecture baseline

This is the working-tree implementation observed in Phase 07A. The Git anchor is `a8f05b4f069b48a0b579d16e7505a1ec781510ed`. Feature code is present as untracked work, so the anchor alone cannot reproduce it. [Audit](CODEBASE_AUDIT.md) · [Metrics](ENGINEERING_METRICS.json)

## Runtime and HTTP boundary

`backend/app/main.py::create_app` loads typed `Settings`, registers safe error handlers, configures CORS and includes the versioned routers. `backend/app/api/system.py::system_router` supplies health and public metadata. `backend/app/api/repositories.py::repository_router` is enabled only by configuration in development/test. Its synchronous handlers call the service layer. Request and response models live in `backend/app/schemas/`. HTTP preview helpers bound serialization and retain completeness metadata.

| Method | Route under `/api/v1` | Boundary |
| --- | --- | --- |
| GET | `/health`, `/info` | System status and public metadata |
| GET | `/repositories`, `/repositories/{repository_id}` | Allowlisted repository list and metadata |
| GET | `/repositories/{repository_id}/commits`, `/files`, `/file` with repository ID prefix | Bounded history, pinned entries and blob ranges |
| POST | `/repositories/{repository_id}/compare` | Git comparison |
| POST | `/repositories/{repository_id}/documentation/ingest` | Typed Markdown ingestion |
| POST | `/repositories/{repository_id}/changes/analyze` | Structured Python deltas |
| POST | `/repositories/{repository_id}/analysis/baseline` | Independent B0 detector |
| POST | `/repositories/{repository_id}/retrieval/search` | Explicit lexical, semantic or hybrid search |
| POST | `/repositories/{repository_id}/analysis/deltarag` | Change-aware retrieval |
| POST | `/repositories/{repository_id}/analysis/verify` | Head-only or temporal claim verification |
| POST | `/repositories/{repository_id}/analysis/verify/oracle` | Pinned candidate diagnostic |

There are 15 application operations, including 13 opt-in repository operations. FastAPI framework routes for OpenAPI and interactive documentation are counted separately. Operator repository IDs stand for local roots. The local HTTP boundary has no per-user authentication and assumes loopback deployment and operator-owned repositories. [Factory](../../../backend/app/main.py) · [Routes](../../../backend/app/api/repositories.py) · [Settings](../../../backend/app/core/config.py)

## Request trace

1. **Pin.** `analyze_deltarag` invokes `DeltaRAGService.analyze` and `pin` in `backend/app/analysis/deltarag_service.py`. `RepositoryService.open` validates the configured root. `resolve_revision` resolves base and head to immutable commits. `GitClient.read` in `backend/app/ingestion/git_client.py` executes bounded read commands. `ChangeService.compare_pinned` in `backend/app/changes/change_service.py` obtains file correspondence and `parse_patch` normalizes hunks.
2. **Extract changes.** `DeltaRAGService.analyze_pinned` passes that same comparison to `SemanticChangeService.analyze_comparison`. `parse_python`, `extract_symbols` and `compare_symbols` construct bounded AST-based changes with historical spans and hunk associations. A parse error, ambiguity or unsupported file is surfaced as a file issue. The analyzer studies syntax.
3. **Build the corpus.** `DocumentationService.ingest_pinned` reads tracked head blobs, parses sections with `parse_markdown` and uses `chunk_spans` for fixed or section-aware chunking. Versioned evidence includes repository, SHA, path, heading, line span, offsets, exact text and hashes. Reading configuration blobs is possible through snapshot access. There is no independent semantic configuration-to-requirement extractor.
4. **Rank.** `change_query_builder.build_query` derives a raw-diff or structured representation. `retrieval_service.PreparedCorpus` builds one request-local corpus. `BM25Index.search` supplies lexical scores. `SentenceTransformerProvider.session` opens the existing local MiniLM, `build_semantic_index` and `semantic_scores` implement bounded dense search, and `reciprocal_rank_fusion` combines rank lists. `add_associations` joins changes and chunks. `deltarag_preview` applies the response bound. Each phase retains provenance and limited/incomplete status.
5. **Verify optionally.** `VerificationService.analyze` pins the same pair and consumes prior retrieval candidates or the separate authorized oracle selectors. `PinnedEvidence.read` reads only the pair. `build_claim` validates exact quotes, `align_claim` maps historical text conservatively, and `source_bundle` prepares a single-revision evidence bundle. `VerificationCalls.assess` consumes the local provider response and `validate_decision` checks typed evidence. `classify` maps independent states. `verification_preview` handles HTTP delivery. This consumes existing documentation claims. The workflow has no requirement derivation or draft generation.
6. **B0 remains independent.** `BaselineService.analyze` uses pins and documents, then `deterministic_detector.detect` extracts and matches references and applies narrowly defined optional rules. Its ranks and findings preserve the historical B0 namespace.

[Git snapshot adapter](../../../backend/app/ingestion/repository_service.py) · [AST assembly](../../../backend/app/changes/semantic_change_service.py) · [Ingestion](../../../backend/app/ingestion/documentation_service.py) · [Change-aware workflow](../../../backend/app/analysis/deltarag_service.py) · [Retrieval](../../../backend/app/retrieval/retrieval_service.py) · [Verification](../../../backend/app/analysis/verification_service.py) · [B0](../../../backend/app/analysis/baseline_service.py)

## Storage, model and lifecycle

The current index is a request-local BM25/dense structure. MiniLM weights are an ignored provider model cache. The ChromaDB implementation exists in Git history as a standalone ingestion prototype. There is no current ChromaDB dependency, repository or retrieval connector. The optional PostgreSQL/pgvector Compose definition provides development infrastructure. Application data flows without a database or worker queue. Local Ollama availability is checked only for verification flows. The historical genuine MiniLM results and scripted Ollama tests have different verification status.

The target research architecture adds independently derived revision requirements, VDRD, coverage, repair planning, three specialized agents, deterministic orchestration, independent validation and separate draft outputs. These boundaries remain proposals. [Research specification](../../research/RESEARCH_SPECIFICATION.md) · [Traceability](RESEARCH_TRACEABILITY_MATRIX.md)
