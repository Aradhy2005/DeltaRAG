# Proposed staging manifest

Candidate inventory for baseline `a8f05b4f069b48a0b579d16e7505a1ec781510ed`. The 133 individually listed paths comprise one modified tracked README, 124 previously untracked paths and the eight Phase 07B deliverables. A–D are for future approval, G needs individual disposition, and E and F are excluded.

## A — Production source (62)

- `backend/app/__init__.py`
- `backend/app/analysis/__init__.py`
- `backend/app/analysis/baseline_service.py`
- `backend/app/analysis/deltarag_service.py`
- `backend/app/analysis/verification_service.py`
- `backend/app/api/__init__.py`
- `backend/app/api/deltarag.py`
- `backend/app/api/documentation.py`
- `backend/app/api/errors.py`
- `backend/app/api/impact.py`
- `backend/app/api/preview.py`
- `backend/app/api/repositories.py`
- `backend/app/api/retrieval.py`
- `backend/app/api/semantic_changes.py`
- `backend/app/api/system.py`
- `backend/app/api/verification.py`
- `backend/app/changes/__init__.py`
- `backend/app/changes/change_service.py`
- `backend/app/changes/diff_parser.py`
- `backend/app/changes/python_parser.py`
- `backend/app/changes/semantic_change_service.py`
- `backend/app/changes/structural_comparator.py`
- `backend/app/changes/symbol_extractor.py`
- `backend/app/core/__init__.py`
- `backend/app/core/config.py`
- `backend/app/detection/__init__.py`
- `backend/app/detection/contradiction_verifier.py`
- `backend/app/detection/deterministic_detector.py`
- `backend/app/detection/deterministic_rules.py`
- `backend/app/detection/reference_extractor.py`
- `backend/app/detection/reference_matcher.py`
- `backend/app/detection/verification_evidence.py`
- `backend/app/ingestion/__init__.py`
- `backend/app/ingestion/chunker.py`
- `backend/app/ingestion/documentation_service.py`
- `backend/app/ingestion/exceptions.py`
- `backend/app/ingestion/file_classifier.py`
- `backend/app/ingestion/git_client.py`
- `backend/app/ingestion/markdown_parser.py`
- `backend/app/ingestion/repository_service.py`
- `backend/app/main.py`
- `backend/app/providers/__init__.py`
- `backend/app/providers/embeddings.py`
- `backend/app/providers/llm.py`
- `backend/app/providers/sentence_transformers.py`
- `backend/app/retrieval/__init__.py`
- `backend/app/retrieval/bm25.py`
- `backend/app/retrieval/change_query_builder.py`
- `backend/app/retrieval/fusion.py`
- `backend/app/retrieval/retrieval_service.py`
- `backend/app/retrieval/semantic_search.py`
- `backend/app/retrieval/tokenizer.py`
- `backend/app/schemas/__init__.py`
- `backend/app/schemas/changes.py`
- `backend/app/schemas/deltarag.py`
- `backend/app/schemas/documentation.py`
- `backend/app/schemas/impact.py`
- `backend/app/schemas/repository.py`
- `backend/app/schemas/retrieval.py`
- `backend/app/schemas/semantic_changes.py`
- `backend/app/schemas/system.py`
- `backend/app/schemas/verification.py`

## B — Tests, fixture builders and experiment runners (23)

- `backend/tests/integration/conftest.py`
- `backend/tests/integration/test_api.py`
- `backend/tests/integration/test_baseline.py`
- `backend/tests/integration/test_deltarag_analysis.py`
- `backend/tests/integration/test_documentation.py`
- `backend/tests/integration/test_repositories.py`
- `backend/tests/integration/test_retrieval.py`
- `backend/tests/integration/test_semantic_changes.py`
- `backend/tests/integration/test_verification_workflow.py`
- `backend/tests/unit/test_baseline_detector.py`
- `backend/tests/unit/test_change_query_builder.py`
- `backend/tests/unit/test_config.py`
- `backend/tests/unit/test_diff_parser.py`
- `backend/tests/unit/test_git_client.py`
- `backend/tests/unit/test_markdown_ingestion.py`
- `backend/tests/unit/test_retrieval_algorithms.py`
- `backend/tests/unit/test_structural_comparator.py`
- `backend/tests/unit/test_temporal_verifier.py`
- `scripts/create_baseline_demo.py`
- `scripts/create_demo_repository.py`
- `scripts/create_verification_demo.py`
- `scripts/run_change_query_demo.py`
- `scripts/run_temporal_verification_demo.py`

## C — Research, audit and project documentation (36)

- `docs/algorithms.md`
- `docs/architecture.md`
- `docs/audit/phase-07a/ARCHITECTURE_BASELINE.md`
- `docs/audit/phase-07a/CODEBASE_AUDIT.md`
- `docs/audit/phase-07a/ENGINEERING_METRICS.json`
- `docs/audit/phase-07a/RESEARCH_TRACEABILITY_MATRIX.md`
- `docs/audit/phase-07a/REVISED_DEVELOPMENT_ROADMAP.md`
- `docs/audit/phase-07a/TEST_VERIFICATION.md`
- `docs/audit/phase-07b/ENGINEERING_METRICS.json`
- `docs/audit/phase-07b/ENVIRONMENT_DIAGNOSTICS.md`
- `docs/audit/phase-07b/ENVIRONMENT_SETUP_PLAN.md`
- `docs/audit/phase-07b/GIT_BASELINE_PLAN.md`
- `docs/audit/phase-07b/PROPOSED_STAGING_MANIFEST.md`
- `docs/audit/phase-07b/REGRESSION_VERIFICATION.md`
- `docs/audit/phase-07b/RESEARCH_SPEC_ALIGNMENT.md`
- `docs/audit/phase-07b/TEMPORAL_VERIFICATION_REVIEW.md`
- `docs/decisions/0001-python-backend.md`
- `docs/development-guide.md`
- `docs/project-status.md`
- `docs/repository-audit.md`
- `docs/requirements.md`
- `docs/research-gaps.md`
- `docs/research/RESEARCH_SPECIFICATION.md`
- `research/baselines/README.md`
- `research/datasets/README.md`
- `research/experiments/README.md`
- `research/experiments/phase06-retrieval-demonstration.md`
- `research/experiments/phase07-change-query-demonstration.md`
- `research/experiments/phase08-temporal-verification-demonstration.md`
- `research/literature/literature-matrix.csv`
- `research/literature/literature-review.md`
- `research/literature/references.bib`
- `research/manuscript/README.md`
- `research/methodology/experimental-protocol.md`
- `research/methodology/research-questions.md`
- `research/results/README.md`

## D — Dependency and runtime manifests (3)

- `backend/.python-version`
- `backend/pyproject.toml`
- `backend/uv.lock`


## E — Generated and temporary exclusions

- Observed `.ruff_cache/`, `.uv-cache/`, `backend/.mypy_cache/`, `backend/.pytest_cache/`, `backend/.ruff_cache/`, `backend/**/__pycache__/` and `demo_repos/`. Keep the synthetic fixture generation code in B.
- `model_cache/` contains the pinned MiniLM safetensors checkpoint. Exclude weights, embedding caches, indices and local databases. Existing ignore roots cover `vectorstore/`, `vector_indexes/`, `chroma_db/` and `.cache/`. No standalone database/index or checkpoint was present in the stageable path inventory.
- Proposed improvements for approval include `.coverage.*`, `coverage.xml`, local model roots such as `.ollama/`, and dedicated benchmark scratch and local database folders. `git check-ignore` showed `.coverage.worker`, `coverage.xml`, `.ollama/x`, `sample.safetensors`, `sample.gguf` and `scratch.sqlite3` unmatched. Prefer explicit directories for weights and databases so intentional fixtures remain reviewable.

## F — Sensitive or local-only exclusions

- `backend/.venv/` and any future `.venv/`, `venv/`, `.uv-python/` and local configurations. The observed virtual environment directory holds multiple environments and ignored tool data.
- `.env`, `.env.*` except the template, and `*.pem`, `*.key`, `*.p12` and `*.pfx`. The scoped Git path query surfaced only `.env.example` among candidate credential, environment, model and database suffixes. Only template key names were displayed.
- `research/datasets/README.md` in C is a plan. No benchmark payload was present there. Future private annotation or repository-path data needs its own license, provenance and publication review.

## G — Individual review required (9)

- `.env.example`
- `.github/workflows/backend-ci.yml`
- `.gitignore`
- `AGENTS.md`
- `CONTRIBUTING.md`
- Local research report withheld from publication.
- `README.md`
- Historical local container configuration withheld from publication.
- Local research material withheld from publication.


Review the tracked README diff, replacement ignore policy, environment template and CI before approval. Confirm the project and contribution instructions. Keep private research artifacts and historical container configuration outside publication. Preserve local evidence while review is pending. [Baseline plan](GIT_BASELINE_PLAN.md)
