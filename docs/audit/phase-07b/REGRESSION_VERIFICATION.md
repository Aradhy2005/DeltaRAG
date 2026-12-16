# Regression verification

**Fresh results, 15 December 2026 IST.** Native Windows managed CPython 3.12.13 and existing project tooling. Docker was unused. Counts below distinguish execution and static inspection.

| Check | Phase 07B result |
| --- | --- |
| Lock | Pass, 65 resolved lock entries, exit 0. |
| Ruff format | Pass, 85 files already formatted, exit 0. |
| Ruff lint | Pass, exit 0. |
| MyPy | Blocked at runtime dependency gate. Direct `librt.internal` import exited 1 under Application Control. No fresh whole-project MyPy result. |
| Pytest collection | Startup import exited 1 on `unicodedata`. Collection was gated before execution. Collected count unavailable. |
| Full default suite | Blocked by pytest startup. Passed, failed, skipped and duration unavailable. |
| Real BM25 | Blocked by the tokenizer's `unicodedata` dependency. No fresh scores or latency. |
| Real MiniLM | Blocked by native dependency chain. Pinned weights exist on disk. No fresh inference, dimension or latency. |
| Hybrid retrieval | Blocked by lexical and dense inputs. No fresh end-to-end ranking. |
| RRF | Pass. A fresh fixture-free import of the real function and assertions produced session `0.03252247488101534`, auth `0.032266458495966696` and config `0.03200204813108039` in descending order. Repeated auth in one ranking contributed once. |
| Existing Phase 08 tests | Blocked by pytest and API import gates. Fresh coverage of source was by inspection. |
| API smoke | Blocked before app startup. Direct FastAPI import exited 1 through `_socket`. No fresh HTTP results. |
| Statement and branch coverage | Unavailable. No installed coverage module in the probed package directory, no coverage tooling in the project lock and no runnable suite. |

## Replay the checks

From the checkout root, set `$p` to the approved Python executable. Capture `$repoRoot = git rev-parse --show-toplevel`, set `UV_CACHE_DIR` to `Join-Path $repoRoot '.uv-cache'` and set `UV_PROJECT_ENVIRONMENT` to `Join-Path $repoRoot 'backend/.venv/phase07b-lockcheck'`. The last path was reserved for the lock check. Run from `backend/`:

```powershell
uv lock --check --offline --python $p
ruff format --check --no-cache . ../scripts
ruff check --no-cache . ../scripts
```

`ruff` denotes the existing Ruff 0.17.6 executable. From the checkout root, set `$sp = (Resolve-Path 'backend/.venv/phase06-base/Lib/site-packages').Path`. The probe command was `& $p -I -B -c 'import importlib,sys; sys.path.insert(0,sys.argv[1]); m=importlib.import_module(sys.argv[2]);print(m.__file__)' $sp $m` for each `$m` in `unicodedata`, `_socket`, `librt.internal`, `fastapi`, `pytest`, `coverage`, `ast`. The Phase 07B failures were confirmed at those gates. Repeating heavier commands would hit the same known denials.

RRF probe, piped to `& $p -B -` from `backend/`:

```python
from app.retrieval.fusion import reciprocal_rank_fusion
scores = reciprocal_rank_fusion(
    (("auth", "session", "auth", "config"), ("session", "config", "auth")), 60
)
assert sorted(scores, key=scores.__getitem__, reverse=True) == ["session", "auth", "config"]
assert scores == {"auth": 1/61+1/63, "session": 1/62+1/61, "config": 1/63+1/62}
print(scores)
```

## Safe full-run sequence once imports pass

The integration fixture in `conftest.py` invokes the local demo builder with `tmp_path / "demo"`. Dedicated baseline and verification fixtures create new repositories under `tmp_path_factory`. Repository and semantic limit tests use temporary repos. Builders write, rename, delete demonstration paths and commit only in the supplied new fixture directory. Git helpers strip inherited `GIT_*` overrides and use test identities/config. Verification uses test doubles except the explicit `real_llm` case, and dense model tests are explicitly opt-in. Assign a new nonexistent child of a disposable temp parent per invocation. Keep bytecode and pytest caches disabled and place any MyPy cache in disposable storage. [Fixtures](../../../backend/tests/integration/conftest.py) · [Verification tests](../../../backend/tests/integration/test_verification_workflow.py)

- From `backend/` on an approved, already provisioned runtime, invoke its Python with `-B -m mypy app tests ../scripts --cache-dir <disposable-cache>` and `-B -m pytest -p no:cacheprovider --collect-only --basetemp <new-temp-dir>`. Then run `-B -m pytest -p no:cacheprovider --basetemp <different-new-temp-dir>`. Confirm the real model flags remain unset for the default run.
- Isolate real lexical and hybrid checks with `tests/unit/test_retrieval_algorithms.py` and `tests/integration/test_retrieval.py`. Enable `DELTARAG_TEST_REAL_MODEL=1` and select `-m real_model` with the two MiniLM integration modules only when the preparation and import gates pass. Record revision, vector size, dataset, warm/cold state and timing method before comparing any latency.
- Run `tests/unit/test_temporal_verifier.py`, `tests/integration/test_verification_workflow.py` and `tests/integration/test_api.py` with the disposable path. Use in-process API smoke first. If an approved loopback server is started separately, check health, info, OpenAPI, then lexical and verification behavior against disposable authorized fixtures. Use only local model endpoints approved for genuine tests.
- With approved coverage tooling, run the same default suite under a coverage wrapper with branch counting and the coverage data file outside the real checkout. Report measured statement and branch percentages separately.

**Historical evidence.** The Phase 08 demonstration reports 208 passed, 3 model skips in 45.41 seconds for its Linux default run, two genuine MiniLM passes in a separate opt-in run, and 34 passes with one LLM skip in the then-working Windows Phase 08 subset. It reports a Windows loopback 503 for unavailable Ollama. Genuine LLM verification remains pending. None of those counts is a Phase 07B outcome. AST inspection counted 115 test declarations, which pytest parametrization can expand into additional cases. [Historical demonstration](../../../research/experiments/phase08-temporal-verification-demonstration.md) · [Phase 07A verification](../phase-07a/TEST_VERIFICATION.md)
