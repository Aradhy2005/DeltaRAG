# Project status

Phase 08 adds optional local claim extraction, historical alignment, citation validation and temporal classification. B0 v1.0.0 and Phase 07 retrieval remain independent experimental controls.

| Area | State |
| --- | --- |
| API | FastAPI factory, typed environment configuration, versioned health and metadata, OpenAPI, explicit CORS, structured event logs, and safe error responses. |
| Engineering | Python 3.12, uv lockfile, separate runtime and development dependencies, Ruff, strict MyPy, Pytest and a GitHub Actions workflow. |
| Git | Authorized local repositories, history, pinned snapshots, bounded text reads, file classification, and structured two-commit diffs. Six opt-in repository routes are available in development and test. |
| Documentation | Repository-wide pinned Markdown discovery, section-aware and fixed-size chunking, exact source provenance, deterministic identities, and one opt-in ingest route with bounded previews. |
| Structured changes | Python AST parsing, lexical symbol matching, normalized property comparisons, historical evidence, and an opt-in analysis route with bounded previews. |
| Deterministic impact | B0 v1.0.0 analyzes pinned structured changes against pinned head documentation. It returns ranked reference candidates, optional explicit-integer and removed-symbol findings, and unmatched records. |
| Retrieval | The opt-in search route uses bounded in-memory BM25 and optional local MiniLM cosine similarity. Hybrid search combines one-based ranks with RRF. Historical evidence and ingestion, indexing and preview completeness are exposed separately. |
| Change-aware retrieval | `POST /api/v1/repositories/{repository_id}/analysis/deltarag` builds queries from raw matching hunks or classified AST fields. A single request-local index serves all queries across the pinned head corpus. Associations retain code, query and chunk evidence by ID. |
| Temporal verification | Optional local Ollama integration, exact claim/citation validation, fixed historical evidence, deterministic temporal labels, and a separate oracle-candidate route. Engineering checks are verified. Genuine generative verification is pending on this workstation. |
| Independent requirement extraction | The opt-in Phase 09 endpoint derives requirements from pinned metadata and source evidence with six versioned rules. Verification uses synthetic Git repositories. [Phase 09 report](phase-09/IMPLEMENTATION_REPORT.md) |
| Independent annotation | Phase 10 adds an offline rubric and Git-validated JSON tooling for separate reviewer packets, explicit alignment and agreement. Only synthetic pilot results are available. [Phase 10 report](phase-10/IMPLEMENTATION_REPORT.md) |
| Requirement evolution | Phase 11 compares pinned requirement sets independently of Markdown and exposes four determinate evolution classes plus explicit uncertainty. [Phase 11 report](phase-11/IMPLEMENTATION_REPORT.md) |
| Development infrastructure | Native Python 3.12 with locked dependencies. Docker, Compose and containerized services are excluded from development and testing. |
| Research | Literature sources, research questions, planned baselines and variants, an evaluation protocol and a workspace for reproducible runs. |
| Future work | Independent requirement coverage auditing, temporal deficiency classification, multi-agent repair, persistence and migrations, remote repository integration, reporting and the frontend. |

The [audit](repository-audit.md) points to the earlier prototypes and sample documents in Git history. The [experimental protocol](../research/methodology/experimental-protocol.md) defines planned research. No labeled benchmark results have been produced.

## Current Windows baseline

Phase 07C verified native CPython 3.12.10 for temporary local testing on synthetic repositories. The default suite collected 211 cases. It passed 208, failed none and skipped three opt-in model cases in 700.26 seconds. The pytest process peaked at 82.83 MiB, excluding child processes. Ruff formatting and lint and live loopback smoke passed. Windows Application Control blocked MyPy's `librt.internal` dependency. Genuine MiniLM and Ollama verification remain pending for this Windows baseline, and coverage was not measured. [Phase 07C verification](audit/phase-07c/REGRESSION_RESULTS.md) · [Proposed research design](research/RESEARCH_SPECIFICATION.md)

## Phase 01 verification

- `uv lock` and `uv sync --locked` completed using uv 0.12.2 and CPython 3.12.13. The primary runtime versions are FastAPI 0.165.2, Pydantic 2.14.4, Pydantic Settings 2.16.4, and Uvicorn 0.55.0. The development versions are HTTPX2 2.18.0, MyPy 2.4.1, Pytest 9.2.0, and Ruff 0.17.6.
- Ruff formatting and lint passed. Strict MyPy passed for 11 Python files. All 17 Pytest cases passed without warnings. Windows Application Control blocked the virtual environment launcher and the compiled MyPy wheel. Verification used the installed CPython directly and the matching pure-Python MyPy wheel from the lockfile.
- A live Uvicorn process returned HTTP 200 for `/api/v1/health`, `/api/v1/info`, `/openapi.json`, and `/docs`. The smoke test used the locked environment with no database or AI provider.
- `docker compose --env-file .env.example config --quiet` passed. The rendered database service binds to loopback and has a named volume and a readiness check. Docker Hub returned Linux AMD64 and ARM64 manifests for the selected tag. The local Docker Engine was unavailable, so PostgreSQL startup and queries remain unverified.
- Git diff, local documentation links, ignore rules, and credential markers in tracked and newly added files were reviewed. No credential files or credential markers were found. GitHub Actions is configured and awaits a hosted run.

## Phase 02 verification

- Git inspection runs independently of Docker and PostgreSQL. The phase adds no Python dependencies. The offline uv lock check resolved the existing 33 locked packages.
- Ruff formatting and lint passed across the backend and demo script. Strict MyPy found no issues in 27 Python files. The complete Pytest suite passed all 55 tests.
- The synthetic fixture comparison used base `8eb4f1337e28f2a8cf4c1008590ad5e054c594d0` and head `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5`. It returned six changed files, eight added lines, seven removed lines, and a rename at 75% similarity. The token expiry changed from 60 to 15 at line one, and the authentication document was unchanged across both snapshots.
- A live Uvicorn process served the Phase 01 system endpoints, OpenAPI, Swagger UI, and all six repository endpoints using the ignored local fixture. The working tree of the fixture remained clean. Tests also exercise reads when a target working tree has uncommitted edits.
- Windows verification invoked the managed CPython directly, used the locked pure-Python MyPy wheel, and ran loopback checks outside the sandbox. The local API is intended for authorized development repositories.
- The Git diff and local documentation links passed checks. The demo repository is ignored and the credential scan found no credential markers in tracked or candidate text files.

Markdown ingestion and structured semantic change analysis can now use the pinned snapshot and diff contracts. See the [implemented algorithms](algorithms.md) and [demonstration commands](development-guide.md#local-git-demonstration).

## Phase 03 verification

- The lock now contains markdown-it-py 4.3.0 and its transitive dependency mdurl 0.1.2. uv installed the locked environment and verified all 35 packages with an offline lock check on CPython 3.12.13.
- Ruff formatting and lint passed. Strict MyPy found no issues in 34 Python files. All 74 Pytest cases passed, including the original 55. Verification used the managed CPython interpreter and the locked pure-Python MyPy wheel on Windows.
- The live API ingested the existing Phase 02 fixture at base `8eb4f1337e28f2a8cf4c1008590ad5e054c594d0` and head `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5`. It processed one document and one chunk at base, and two documents and two chunks at head. Both results were complete and skipped zero files.
- The authentication sentence remained on line 1 and shared content fingerprint `f24cd56240bac703d7a84eeb37ae25ce00d764d835522da74d7e761716ecdd82`. Its section-aware chunk ID changed from `f8df34843455850be5de07d0d223bd893099a92efd8cb1857aa8ba1851a88e40` to `d5b210ee64667374a5d26e9200469e2bd300219ae7f9672d06d428277da609db`. The fixed-size strategy also returned source evidence.
- Health, info, OpenAPI, Swagger UI, all Phase 02 Git routes, and documentation ingestion passed live checks. An uncommitted edit in a disposable copy changed neither ingest. The existing fixture was left untouched.
- Git diff and local Markdown link checks passed. The generated demonstration repository remains ignored, and DeltaRAG's Git history was untouched.
- The Git and documentation evidence contracts are available for structured semantic change extraction. The [algorithms](algorithms.md#implemented-documentation-ingestion) and [PowerShell demonstration](development-guide.md#version-aware-documentation-ingestion) describe the supported formats, provenance rules, and limits.

## Phase 04 verification

- The analyzer uses the Python 3.12 standard library. No dependencies were added, and the offline uv lock check resolved the existing 35 packages.
- Ruff formatting and lint passed. Strict MyPy found no issues in 43 Python files. All 105 Pytest cases passed, including the original 74. Windows verification used the managed CPython interpreter and the locked pure-Python MyPy wheel.
- The live API analyzed five Python files at base `8eb4f1337e28f2a8cf4c1008590ad5e054c594d0` and head `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5`. It returned four literal value changes, one removed function, and one body change across a Git-detected file rename. The result was complete.
- Record `5ddf0bba70255ca60a20223098cb75fa92ca24792c8e7df8b61001a2d0c1dd21` reported `CONSTANT_VALUE_CHANGED` for `TOKEN_EXPIRY_MINUTES`, with literal values `60` and `15`, exact historical excerpts at `config/auth.py` line 1, and matching old and new diff lines.
- A separate temporary fixture returned `CLASS_BASE_CHANGED`, `PARAMETER_DEFAULT_CHANGED`, `RETURN_ANNOTATION_CHANGED`, and `FUNCTION_BODY_CHANGED`. Live regressions passed for the system routes, OpenAPI, Git inspection and comparison, and documentation ingestion. The existing demonstration repository was untouched.
- Git diff and local Markdown link checks passed, and the credential scan found no markers in tracked or candidate text files. Generated demonstrations remain ignored. DeltaRAG's Git history was untouched.
- The structured source and documentation evidence contracts are ready for deterministic documentation impact detection. See the [analysis methodology](algorithms.md#implemented-python-structural-analysis) and [PowerShell demonstration](development-guide.md#structured-python-change-analysis).

## Phase 05 verification

- B0 v1.0.0 adds no dependency. The offline lock check resolved the same 35 packages.
- Ruff formatting and lint passed. Strict MyPy found no issues in 55 Python files. All 125 Pytest cases passed, including the original 105. Windows verification used managed CPython 3.12.13 and the locked pure-Python MyPy wheel.
- The original Phase 02 synthetic fixture returned six unmatched changes, zero candidates and zero findings with complete processing. `TOKEN_EXPIRY_MINUTES` was `NO_MATCH` because the head documentation used only the semantic wording “one hour.”
- The separate A–G fixture at `demo_repos/phase05-b0-verification` used base `5709cfea477aab322b288e9338ad6a54f801a4b1` and head `1e1f1cefb40fba148841fe52a74726310f3d32b1`. It processed three structured changes and seven documents. All three changes matched at least one document. Four documents had candidates and two had rule findings. Disabling rules left the ordered candidates and IDs unchanged.
- Cases A and E produced possible outdated-literal and removed-reference findings respectively. C and F produced reference candidates only. B, D and G produced no candidates. The explicit literal evidence was `TOKEN_EXPIRY_MINUTES defaults to 60.` at line 1 of `docs/a-explicit-stale.md`.
- Health, information, OpenAPI, Swagger UI, all earlier repository routes, and the new baseline endpoint passed live checks. Both synthetic repositories remained unchanged during analysis. Git diff and local Markdown link checks passed, and the credential scan found no markers in tracked or candidate text files.
- B0 is ready to serve as the comparison baseline for lexical, semantic, and hybrid retrieval experiments. The [baseline methodology](algorithms.md#implemented-b0-deterministic-baseline) and [PowerShell demonstration](development-guide.md#deterministic-documentation-impact-baseline) record the method and limits.

## Phase 06 verification

- The offline lock check resolved 65 entries. The lock adds the optional Sentence Transformers 5.2.3, Transformers 4.57.6, Hugging Face Hub 0.36.2, and PyTorch 2.10.0 CPU stack. The pinned MiniLM revision is `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`.
- The default suite completed with 142 passing tests and one explicitly skipped real-model test. It includes all 125 Phase 05 tests. The 17 offline retrieval tests also passed in a separate 33-package environment with neither Sentence Transformers nor PyTorch installed. Ruff formatting and lint passed. Strict MyPy passed across 68 Python files.
- Windows loopback regression checks returned 200 for the existing system, OpenAPI and repository routes. B0 returned the same six complete unmatched records on the Phase 02 fixture and four candidates and two findings on the Phase 05 fixture. Optional rule toggling left candidate IDs and order unchanged. Neither fixture was overwritten.
- Windows lexical retrieval completed on both fixtures. The model preparation command fetched the pinned safetensors and tokenizer files. Windows Application Control blocked the native `regex` extension during Transformer startup. Semantic and hybrid requests returned the expected `503 embedding_unavailable` on this host. OS protections were left in place.
- Genuine MiniLM inference passed the separate integration test in an isolated local Linux verification environment. The loaded model reported 384 dimensions and a 256-token limit. The same environment completed all three retrieval modes against both pinned fixtures with the predeclared query. The paraphrased authentication document ranked third in all three modes in the seven-document fixture. The [execution record](../research/experiments/phase06-retrieval-demonstration.md) gives rankings, scores, timings, model version and corpus fingerprints.
- Phase 06 is verified on the local Linux CPU runtime and provides the retrieval boundary for later work. Windows dense-mode execution remains constrained by the host policy. Full B1, B3, B4 and D1 experiments still require query and verification stages.

## Phase 07 verification

- Default Linux suite with base dependencies passed **174 tests** and skipped the two model-dependent tests. The separate pinned MiniLM CPU run passed **both** model-dependent tests. Managed Windows CPython passed the **32 focused Phase 07 tests** and skipped its real-model case. The lock check resolved the unchanged 65 entries, Ruff formatting and lint passed, and strict MyPy passed across 75 files.
- Windows loopback returned 200 for the new structured lexical analysis and exposed it in OpenAPI. The base-only runtime returned explicit `503 embedding_unavailable` for hybrid. The full Q0–Q3 demonstrations ran on the inspected Phase 06 Linux image using the existing offline model cache.
- Both fixtures retained their worktree and ref state. Earlier endpoint checks and B0 passed with six complete unmatched changes in Phase 02 and four candidates and two findings in Phase 05. Rules disabled preserved candidate identities and ordering.
- For the `TOKEN_EXPIRY_MINUTES` change, the paraphrased authentication target ranked first in Q1, Q2 and Q3 in Phase 02. In the seven-document Phase 05 fixture it ranked third in Q1 and fourth in Q2 and was absent from Q0 and Q3's returned lists. In Q3 the corrected document ranked first and the unrelated numeric document ranked third for that change. These are retrieval-stage observations, with no contradiction verdict.
- Phase 07 provides pinned source, deterministic query and ranked documentation evidence for Phase 08. The [execution record](../research/experiments/phase07-change-query-demonstration.md) contains all generated queries, rankings, exact historical excerpts, model and corpus identities, timings and response examples.

## Phase 08 verification

- The complete Linux default suite passed **208 tests** with three model-dependent cases skipped. The two existing opt-in MiniLM tests passed on Linux CPU. The focused Windows suite passed **34 tests** and skipped the real Ollama test.
- The new live Windows verification route returned the safe `503 llm_unavailable` response when no Ollama service was listening. OpenAPI registered both verification routes. The earlier lexical route still returned 200, and an unauthorized repository ID returned 404.
- The separate Phase 08 fixture uses base `8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f` and head `d3ad6a912d6ee51832fbf668986a9aaa79fc7873`. Tests exercised all A–J contract outcomes with a labeled test double, including the synchronized edit, the isolated-declaration abstention, ambiguous alignment and rejected injection instruction.
- Genuine Ollama inference is pending. No authorized prepared local model was reachable, and no application-startup downloads or off-host inference were used. See the [execution record](../research/experiments/phase08-temporal-verification-demonstration.md) for limits, exact commands and test disclosure.
