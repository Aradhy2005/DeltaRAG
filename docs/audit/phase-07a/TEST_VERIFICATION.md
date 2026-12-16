# Phase 07A test and verification record

**Audit date** — 15 December 2026, Asia/Calcutta. Windows host, managed CPython **3.12.13**, Git **2.55.0.windows.3**, uv **0.12.2**. Tests and tooling used the already-installed environment. No dependency upgrade, model download, service startup, or OS policy change formed part of this audit.

## Fresh commands and outcomes

Commands below run from `backend\` unless noted. `$auditPython` is the existing managed CPython executable at `$approvedPython`. The base probe used `backend\.venv\phase06-base\Lib\site-packages` on `PYTHONPATH`. The dense probe selected the installed `backend\.venv\phase06\Lib\site-packages` instead. Startup used `-B` to avoid bytecode writes.

| Fresh check | Command or equivalent probe | Outcome and elapsed |
| --- | --- | --- |
| Lock | `uv lock --check --offline --python $auditPython` with existing cache and unused audit environment path | Passed, 65 lock entries, resolver reported 1 ms. |
| Formatting | `.\.venv\phase06-base\Scripts\ruff.exe format --check --no-cache . ../scripts` | Passed, 85 Python files already formatted. |
| Lint | `.\.venv\phase06-base\Scripts\ruff.exe check --no-cache . ../scripts` | Passed. |
| Strict typing | `& $auditPython -B -m mypy --no-incremental --cache-dir NUL app tests ../scripts` with existing pure-Python MyPy directory prepended | Blocked before checking source. Windows Application Control denied `librt.internal`. Earlier successful strict checks remain historical. |
| Discovery | `& $auditPython -B -m pytest --collect-only -q -p no:cacheprovider` | Exit 1 before collection. Windows Application Control blocked `unicodedata` while Pytest imported. The ordinary collection attempt yielded after 10 s and later exited. The separately approved read-only retry returned in 0.778 s. |
| Focused fixture-free subset | `& $auditPython -B -m pytest -q -ra -p no:cacheprovider tests/unit/test_retrieval_algorithms.py tests/unit/test_change_query_builder.py tests/unit/test_diff_parser.py tests/unit/test_markdown_ingestion.py tests/unit/test_structural_comparator.py tests/unit/test_baseline_detector.py tests/unit/test_temporal_verifier.py tests/integration/test_api.py` | Exit 1 after 5.234 s. Same `unicodedata` import denial before test execution. |
| Full default suite | `& $auditPython -B -m pytest -q -ra -p no:cacheprovider`, proposed with offline flags | Automatic approval review rejected this action because it can create temporary Git repositories/caches under an audit restriction. It did not launch. |
| Lexical only | Imported `BM25Index` and attempted to score three invented strings in memory using `k1=1.5, b=0.75`. No target repository. | Exit 1 in 0.599 s. `app.retrieval.tokenizer` could not import `unicodedata`. No BM25 scores returned. |
| Dense only | Imported `SentenceTransformerProvider` with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, then planned to encode an invented query and two invented strings with the existing weights. | Exit 1 in 3.495 s. Application Control blocked `_socket` during importlib metadata initialization. No model was loaded or run. |
| RRF arithmetic only | `python -B -c`, import `reciprocal_rank_fusion` and apply `k=60` to `[[alpha,beta],[beta,gamma]]` | Passed in 2.888 s. Beta `0.03252247488101534`, alpha `0.01639344262295082`, gamma `0.016129032258064516`. This checks fusion arithmetic alone. |
| Fixture-backed service smoke | Proposed in-process TestClient lexical/dense/hybrid requests on pre-existing demonstration repositories | Automatic approval review rejected the combined action because it read excluded generated fixtures and initialized the model runtime. Separate in-memory probes were performed as listed. There is no freshly measured HTTP status for lexical or dense retrieval. |
| Coverage | Checked configured tooling and existing coverage/Pytest coverage package availability | No coverage runner was found in the inspected base environment and Pytest could not start. Fresh line/branch coverage unavailable. |
| Linux access | `wsl --list --quiet`, `docker desktop status` | WSL denied access in this audit context. Docker Desktop did not report a running instance at the time checked. No Linux runtime was started. |

Pytest probes set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, removed the model-test opt-in flags from the command environment, and disabled the cache plugin. The audited fixture builders and their subprocess use were read as source. No audit command ran arbitrary code from a repository under examination.

**Fresh suite totals** — Discovered, executed, passed, failed and skipped case counts and runtime are all unavailable because collection did not begin. Exit 1 here refers to a launcher/import failure, so it cannot be classified as a failing test case. The static count is 115 declared test functions across 17 test modules, plus a shared fixture file. Parametrization expands this number in a working runtime. See [metrics](ENGINEERING_METRICS.json).

## Historical records

| Phase | Previously reported default tests | Separate verification |
| --- | ---: | --- |
| 03 | 74 passed | Recorded Windows checks. |
| 06 | 142 passed | One opt-in case skipped by default. The record reports genuine local Linux MiniLM inference and Windows HTTP 503 when native embeddings were unavailable. |
| 07 | 174 passed | Two separately executed MiniLM tests passed on Linux. A larger synthetic fixture missed the authentication paraphrase at Q3@5 for the token-expiry change. |
| Existing Phase 08 | 208 passed, 3 skipped | Two opt-in MiniLM cases passed separately on Linux. The generative Ollama test is pending. The A–J claim tests used a scripted test double. |

Counts are cumulative snapshots of evolving suites. Recorded fixture latencies and ranks are historical engineering observations. They are not independent evaluation results. [Status](../../project-status.md) · [Phase 06](../../../research/experiments/phase06-retrieval-demonstration.md) · [Phase 07](../../../research/experiments/phase07-change-query-demonstration.md) · [Phase 08](../../../research/experiments/phase08-temporal-verification-demonstration.md)

## Approved rerun strategy

Use an organization-approved Linux or WSL environment with the same CPython range, inspected dependencies from the existing lock, and the prepared local model revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Use a read-only source mount for model/code inspection and disposable local test storage for the test-built Git fixtures. Authorization for those writes is required by the approval result above. Prepare packages/model outside the audit run when authorized, and set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` for evaluation. Run lexical only first, run both real MiniLM opt-ins separately, and confirm actual embedding output. Run coverage only with existing or separately approved coverage tooling.

~~~sh
uv lock --check --offline
uv run --locked --offline ruff format --check . ../scripts
uv run --locked --offline ruff check . ../scripts
uv run --locked --offline mypy app tests ../scripts
uv run --locked --offline pytest --collect-only -q
uv run --locked --offline pytest -q -ra
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 DELTARAG_TEST_REAL_MODEL=1 \
  uv run --locked --offline --extra embeddings pytest -q -m real_model
~~~

The proposed commands are reproducibility instructions and require a pre-provisioned environment. Coverage, actual model ranks, and any new failures belong in a section distinct from historical evidence.
