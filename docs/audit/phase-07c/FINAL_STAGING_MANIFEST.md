# Final staging manifest for approval

**Proposed scope** — 136 exact paths. The previous 133 paths were checked against the live Git inventory. The proposal keeps 130 of them, including the safe environment template, and adds the six Phase 07C reports. Approval is pending for both these paths and the ignore additions below. Git's index is untouched.

### Production source (62)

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

### Tests, fixture builders and experiment runners (23)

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

### Dependency and runtime manifests (3)

- `backend/.python-version`
- `backend/pyproject.toml`
- `backend/uv.lock`

### Project and research documentation (42)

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
- `docs/audit/phase-07c/ENGINEERING_METRICS.json`
- `docs/audit/phase-07c/FINAL_STAGING_MANIFEST.md`
- `docs/audit/phase-07c/GIT_BASELINE_VERIFICATION.md`
- `docs/audit/phase-07c/PHASE_07C_COMPLETION.md`
- `docs/audit/phase-07c/REGRESSION_RESULTS.md`
- `docs/audit/phase-07c/RUNTIME_RECOVERY.md`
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

### Project governance, configuration and CI (6)

- `.env.example`
- `.github/workflows/backend-ci.yml`
- `.gitignore`
- `AGENTS.md`
- `CONTRIBUTING.md`
- `README.md`

## Withheld paths

| Path | Disposition |
| --- | --- |
| Local research report | Excluded from publication. |
| Local research material | Excluded from publication. The maintained specification is included. |
| `compose.yaml` | Preserve the historical definition locally. It is outside the permanent no-container workflow. |

Keep credentials, private environment files, virtual environments, downloaded weights, generated indexes, local databases, temporary Git repositories, logs, caches, build artifacts and unapproved benchmark/annotation data outside this baseline. The dataset directory currently contributes a planning README. Synthetic fixture builders and test code are included.

## Exact proposed append to .gitignore

```gitignore
.coverage.*
coverage.xml
test-results/
*.log
.ollama/
*.safetensors
*.gguf
/local_databases/
/research/local-data/
/*.pdf
/docs/research/*.pptx
/compose.yaml
```

The approved-to-review file list includes the current `.gitignore` path. The proposed append itself awaits approval. A temporary Git excludes file verified 19 excluded examples and five visible controls. The existing `!.env.example` exception was retained. [Git verification](GIT_BASELINE_VERIFICATION.md)
