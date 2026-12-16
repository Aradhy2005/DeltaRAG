# DeltaRAG

**Version-Aware Retrieval-Augmented Generation with Selective Agentic Verification for Documentation Change Impact Analysis**

When source code changes an interface, default, or behavior, the related documentation can remain plausible while becoming incorrect. DeltaRAG is a research and software-maintenance project that investigates how to find those documents and show reviewers which change made them inconsistent.

The proposed system compares immutable Git snapshots, retrieves related documentation using structured queries and hybrid search, then checks each claim against base and head code evidence. Retrieval-augmented generation gives the verifier repository-specific evidence. Optional, budgeted exploration can gather additional context when initial evidence is insufficient. The project will measure whether these techniques improve localization and evidence quality under comparable conditions.

## Current implementation

The FastAPI foundation runs on Python 3.12 without a database or AI credentials. It exposes:

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/health` | API liveness |
| `GET /api/v1/info` | Public name, version, and environment |
| `GET /openapi.json` | OpenAPI contract |
| `GET /docs` | Interactive API documentation |

Phase 02 adds read-only local Git analysis. It resolves branch, tag, and commit references, reads committed snapshots, and compares two revisions with file changes and line-numbered hunks. The repository API is disabled by default. The [demonstration guide](docs/development-guide.md#local-git-demonstration) shows how to opt in and inspect a synthetic example.

Phase 03 discovers Markdown across an immutable Git snapshot and generates section-aware or fixed-size chunks. Chunks carry verbatim source, line ranges, and version-specific identifiers. The [ingestion demonstration](docs/development-guide.md#version-aware-documentation-ingestion) shows how to compare the evidence from two revisions.

Phase 04 compares Python ASTs from pinned Git snapshots. It reports observed changes to assignments, signatures, bodies, classes, decorators, imports, and docstrings with historical excerpts and matching Git hunks. The [structured analysis demonstration](docs/development-guide.md#structured-python-change-analysis) runs the opt-in endpoint against the same fixture.

Phase 05 runs **B0 v1.0.0**, a deterministic documentation impact baseline. It searches committed head documentation for references to structured code changes and reports ranked candidates and separate narrow rule findings. The [baseline demonstration](docs/development-guide.md#deterministic-documentation-impact-baseline) covers explicit, updated, and unmatched examples.

Phase 06 adds **lexical, semantic, and hybrid retrieval** against a pinned documentation snapshot. BM25 needs only the base installation. Semantic and hybrid search use the optional local CPU MiniLM model. All three return exact historical evidence and processing status. See the [retrieval setup](docs/development-guide.md#version-aware-retrieval), [ranking methods](docs/algorithms.md#implemented-version-aware-retrieval), and [recorded demonstration](research/experiments/phase06-retrieval-demonstration.md).

Phase 07 connects the Git and AST analyzers to retrieval. Supply base and head revisions to generate a raw-diff or structured query for each eligible change. All queries in a request share one pinned head corpus. The results link ranked document chunks to the exact code change and query. See the [change-aware endpoint](docs/development-guide.md#structured-change-aware-retrieval) and [measured Q0–Q3 demonstration](research/experiments/phase07-change-query-demonstration.md).

Phase 08 adds **evidence-grounded temporal verification**. The opt-in endpoint extracts exact documentation claims with a prepared local Ollama model, aligns historical quotations, validates citations against Git snapshots and classifies the two independently assessed sides in Python. See the [verification setup](docs/development-guide.md#temporal-verification) and [Phase 08 execution record](research/experiments/phase08-temporal-verification-demonstration.md).

Phase 09 adds **independent documentation requirement extraction** for one pinned Python repository revision. It derives structured requirements from supported metadata and source without reading README content or using a model. [API contract and synthetic example](docs/phase-09/REQUIREMENT_SCHEMA.md)

See [project status](docs/project-status.md) for verified functionality and remaining work.

## Local development

DeltaRAG development and regression testing use no Docker, Docker Compose or containerized services. Use an approved native Windows CPython 3.12 x64 interpreter and the locked uv environment. Follow the PowerShell commands to create an isolated environment, start Uvicorn on loopback and run the tests. CPython 3.12.10 was approved for temporary local compatibility testing only. [Development guide](docs/development-guide.md)

The Windows baseline collected 211 tests, passed 208, and skipped three opt-in model cases. Ruff and the synthetic API smoke passed. Windows Application Control blocked MyPy's `librt.internal` extension. Genuine MiniLM and Ollama inference were outside this verification run, and coverage was not measured. [Phase 07C verification](docs/audit/phase-07c/REGRESSION_RESULTS.md)

Version-Aware Documentation Requirement Differencing (VDRD), independent requirement coverage auditing and multi-agent documentation repair remain proposed research. [Research specification](docs/research/RESEARCH_SPECIFICATION.md)

## Project references

- [Repository audit](docs/repository-audit.md) and [architecture](docs/architecture.md)
- [Requirements](docs/requirements.md) and [algorithms](docs/algorithms.md)
- [Research questions](research/methodology/research-questions.md) and [experimental protocol](research/methodology/experimental-protocol.md)
- [Contributing](CONTRIBUTING.md) and [engineering instructions](AGENTS.md)
