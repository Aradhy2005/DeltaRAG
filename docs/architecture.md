# Architecture

The Python 3.12 FastAPI service uses `app/api` for HTTP routing and errors, `app/core` for configuration, and `app/schemas` for validated contracts. The factory registers the existing system endpoints and can enable local inspection routes independently. [ADR 0001](decisions/0001-python-backend.md)

Phase 02 adds `app/ingestion` for repository authorization, read-only Git CLI operations, snapshot access and file classification. `app/changes` compares pinned snapshots and parses unified diff hunks. These services are testable without HTTP. Synchronous route functions run their Git operations outside the async event loop.

Phase 03 adds the documentation service, Markdown parser, and chunker in `app/ingestion`. Discovery and blob reads use the existing repository service with one resolved commit per ingest. The parser and chunker are independent of FastAPI and Git. The service returns typed sections, chunks, skip counts, and summaries. The opt-in repository route encodes a bounded JSON preview. Each request computes its result in memory without shared cache, background jobs, or persistence.

Phase 04 adds a Python parser, symbol extractor and structural comparator in `app/changes`. These modules operate on bytes and ASTs without FastAPI or Git. The semantic change service invokes the existing pinned Git comparison, reads the corresponding blob IDs and joins structural deltas to historical excerpts and changed diff lines. The repository API uses the same authorization and activation settings and returns a bounded JSON preview with separate completeness indicators.

Phase 05 adds the independent B0 workflow in `app/analysis/baseline_service.py` and the matcher and rules in `app/detection`. The workflow opens one authorized repository, resolves both endpoints once, and calls the internal structural and head-documentation services with pinned IDs. Matching indexes verbatim Markdown using bounded in-memory postings. Rule findings remain separate from ranked candidates, and the repository route applies its byte budget after the internal analysis.

Phase 06 adds `app/retrieval` for technical tokenization, BM25 postings, bounded semantic subdivision and cosine scoring, and Reciprocal Rank Fusion. The retrieval service calls the existing internal ingestion path for one authorized revision. Each request builds its own in-memory corpus. `app/providers` defines the embedding interface and lazily loads one local CPU model per enabled application. Synchronous repository routes execute outside the event loop. The retrieval preview has a separate byte budget. The B0 workflow remains independent.

Phase 07 adds `app/analysis/deltarag_service.py` and a deterministic change query builder. One Git comparison supplies the AST analyzer with file pairs and the unstructured strategy with actual diff hunks. The service ingests head once and uses the Phase 06 `PreparedCorpus` for all queries, holding one model session for the entire dense request. Code evidence, query provenance, ranked associations, and unique documentation chunks use separate ID-linked collections. HTTP drops whole change groups when applying its response budget and keeps their relationships intact. The application exposes the independent manual retrieval and B0 entry points alongside the new route.

Phase 08 adds a verification service using the same pinned comparison and Phase 07 associations. The Ollama adapter is optional and accepts only literal loopback origins. The evidence layer re-reads named tracked blobs by SHA and builds separate base and head bundles. Prompts produce typed suggestions. Python validates exact quotations, citations and snapshot roles, applies conservative syntax-to-behavior guards, and maps independent decisions to temporal labels. The diagnostic oracle route accepts pinned chunk and change IDs and skips retrieval. Per-request model output reuse and hard limits bound the work. HTTP previews keep each finding and its evidence together.

Git analysis and documentation ingestion run independently of persistence and migrations. API startup requires no database, embedding provider or AI credentials. Development and testing exclude Docker, Docker Compose and containerized services. The historical Compose definition is a local archive outside the source baseline.

Phase 09 adds a separate requirement extraction path. It uses one authorized Git commit, bounded static metadata and AST parsing, and a versioned policy that separates facts from documentation obligations. The endpoint returns stable IDs, applicability, evidence and completeness diagnostics. Markdown and model providers are outside this path. [Phase 09 architecture and limits](phase-09/IMPLEMENTATION_REPORT.md)

Phase 10 places annotation tooling in the offline `backend/research_annotations` package. The CLI can validate repository evidence and compare two separate reviewer packets against explicit same-revision alignment. Application inputs and HTTP routes do not read these packets. [Annotation schema](phase-10/ANNOTATION_SCHEMA.md)

Phase 11 adds a Git-facing VDRD service and a pure comparator. The service pins both refs before reusing the extractor. The comparator applies exact identity, policy, applicability and fact checks and keeps separate evidence for each revision. An opt-in endpoint returns a bounded record preview and full classification counts. [VDRD alignment contract](phase-11/ALIGNMENT_CONTRACT.md)

## Planned application boundaries

| Packages or workspace | Responsibility |
| --- | --- |
| `app/integrations` | Remote repository access, private authentication and signed webhooks. |
| `app/changes`, `app/ingestion` | Extend structural analysis to additional source languages when needed. |
| `app/models`, `backend/migrations` | SQLAlchemy persistence models and Alembic migrations for PostgreSQL and pgvector. Keep storage types internal. |
| `app/agents` | Investigate missing evidence using a bounded controller when fixed evidence collection leaves a claim unresolved. |
| `app/analysis`, `app/reports` | Orchestrate the custom RAG pipeline and produce versioned reports with validated evidence, uncertainty, and provenance. |
| `frontend/` | Planned Next.js, TypeScript and Tailwind CSS UI consuming the versioned HTTP contract. |
| `infrastructure/`, `scripts/`, `backend/tests/fixtures/` | Add deployment assets, repeatable scripts, and shared test data when needed. |

The implemented flow is Git snapshots → structural changes → change-aware queries → ranked historical evidence → optional local model verification. Domain operations consume typed records and source references and remain usable without an HTTP server.

Repository IDs resolve through operator configuration. The engine requires ordinary local working trees with metadata inside the authorized root and reads committed Git objects. HTTP callers cannot supply filesystem roots or remote URLs. Git execution uses an allowlist with time and output limits. The adapter strips inherited Git variables, retains Git safe-directory enforcement, and disables credential prompts, lazy fetches, external diff drivers and text conversion. It does not run hooks or repository code. The local API is limited to development and test modes and has no authentication boundary. Authorized repositories must stay under operator control during requests. Filesystem checks cannot make an actively replaced directory safe.
