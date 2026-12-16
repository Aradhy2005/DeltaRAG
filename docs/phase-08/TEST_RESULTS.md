# Phase 08 test results

The verified starting point is the Phase 07C native Windows run on foundation commit `059bf1366a47596e4422a7b3071521ce0482c002`. It collected 211 cases and recorded 208 passes, zero failures and three model-dependent skips. Phase 08 used the same approved CPython 3.12.10 x64 environment and unchanged dependency lock. [Foundation test results](../audit/phase-07c/REGRESSION_RESULTS.md)

## Verification procedure

1. Compiled the nine changed Python paths without writing bytecode and imported the seven changed production modules without MyPy or librt.
2. Ran the deterministic unit tests and the deterministic API integration test separately. The API test creates a disposable two-commit Git repository and checks a provider-disabled client, changed configuration, an actual rename, a removed file, invalid paths and revisions, and the unchanged legacy HTTP 503 behavior.
3. Ran the existing temporal unit and integration files. Their local provider double exercises extraction, citation checks and assessments. The real Ollama case retains its explicit opt-in.
4. Ran Ruff formatting and lint, then collected and executed the full default suite.
5. Ran real Uvicorn HTTP requests on an ephemeral loopback port against a synthetic repository and validated the unchanged dependency lock offline.

The pytest invocations used `python -B -m pytest -q -ra -p no:cacheprovider` with separate disposable fixture roots and JUnit reports. The default run used the same options through `pytest.main` to sample Windows peak working set for the pytest process, excluding child processes. Model opt-in variables were cleared and model hubs remained offline. No production repository, downloaded weight, Docker, WSL2 or blocked type-checker dependency was used.

## Focused and static results

| Check | Passed | Failed | Skipped | Reported duration |
| --- | ---: | ---: | ---: | ---: |
| Deterministic unit cases | 33 | 0 | 0 | 2.11 s |
| Deterministic API integration | 1 | 0 | 0 | 20.65 s |
| Existing temporal regression | 34 | 0 | 1 | 272.53 s |

Syntax and imports passed. Ruff reported all 88 Python files formatted and lint clean. The focused legacy skip was genuine Ollama. The full default suite collected 245 cases in 3.42 seconds.

## Complete default suite

| Measure | Foundation | Phase 08 |
| --- | ---: | ---: |
| Collected | 211 | 245 |
| Passed | 208 | 242 |
| Failed | 0 | 0 |
| Collection or execution errors | 0 | 0 |
| Skipped | 3 | 3 |
| Pytest execution time | 700.26 s | 724.45 s |

The default run exited zero. Its JUnit report counted 245 cases, zero failures and zero errors. The three skips were the two genuine MiniLM cases and one genuine Ollama case. `pytest.main` wall time was 724.852 seconds, with a peak pytest process working set of 90,312,704 bytes (86.13 MiB). The memory figure excludes Git and other child processes. The suite asserted that neither `librt` nor `mypy` was loaded.

## Loopback smoke and lock

The smoke used Uvicorn bound to `127.0.0.1` on an ephemeral port. Health and OpenAPI returned HTTP 200. Four requests to the deterministic endpoint returned HTTP 200 and `NEWLY_CONTRADICTED` for the same structured token-expiry constant assertion, with independently pinned evidence on both sides. The legacy endpoint returned HTTP 503 and `llm_unavailable` with the provider disabled. The server shut down and the smoke process confirmed that it had loaded neither `librt` nor MyPy.

The repository was prepared with `scripts/create_demo_repository.py`. Its base SHA was `8eb4f1337e28f2a8cf4c1008590ad5e054c594d0` and its target SHA was `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5`. The request selected the `CONSTANT` assertion for `TOKEN_EXPIRY_MINUTES` in `config/auth.py`, expected `60`. End-to-end HTTP timings in order were 1,529.389, 1,710.622, 1,719.826 and 1,690.199 ms. After discarding the first request, the remaining three had a median of 1,710.622 ms. This measures loopback transport, authorization, Git work, evaluation and serialization on one fixture and machine.

`uv lock --check --offline --no-python-downloads` resolved 65 entries with the approved CPython. The `backend/uv.lock` SHA-256 remained `b59351f5b66c0b3a64821817ce12a3504f42be6ec729c0a8d66996ba293e0959`.

## Known measurement limits

MyPy remains blocked by Windows Application Control and was not invoked. Coverage was not collected. Genuine MiniLM and Ollama results are unavailable in the approved environment. Synthetic support decisions and elapsed times do not establish real-world research accuracy or VDRD effectiveness.
