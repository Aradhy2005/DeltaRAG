# Phase 09 verification

Local verification uses the existing native Windows x64 CPython 3.12.10 development runtime and the locked dependencies. The test profile disables model opt-ins and third-party pytest plugin auto-loading and uses disposable synthetic repositories. No Docker, WSL2, real model, blocked MyPy or librt component is used locally. Hosted Linux CI ran MyPy after publication.

From `backend/`, use the approved interpreter for `python -B -m pytest -p no:cacheprovider --collect-only -q` and for the targeted tests in `tests/unit/test_requirement_extraction.py` and `tests/integration/test_requirement_extraction_api.py`. The full run calls `pytest.main` with `-p no:cacheprovider -q -ra --basetemp <new-fixtures> --junitxml <run.xml>`. The wrapper reads the pytest process peak working set through Windows `K32GetProcessMemoryInfo`. Child Git processes are excluded. Ruff uses `ruff format --check --no-cache . ../scripts` and `ruff check --no-cache . ../scripts`.

The offline check `uv lock --check --offline --no-python-downloads --python <approved-python>` resolved 65 packages. The committed lock blob SHA-256 is `b59351f5b66c0b3a64821817ce12a3504f42be6ec729c0a8d66996ba293e0959`. This Windows checkout uses CRLF line endings for tracked text. The Git lock blob remains unchanged.

Syntax compilation and application imports passed. Ruff reported 94 formatted files and lint passed. All 16 published OpenAPI operations and their existing component schemas compared equal. The only new operation was the extraction POST.

The first full run collected 257 cases and recorded 253 passes, one failure and three skips in 393.55 seconds. The failing symlink fixture used a direct Git call that inherited malformed Git environment configuration. It now uses the existing isolated Git fixture helper and explicitly tests malformed inherited configuration. The final targeted run passed all 12 Phase 09 cases in 17.66 seconds.

| Final default regression | Observed |
| --- | ---: |
| Collected | 257 |
| Passed | 254 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 3 |
| Blocked pytest cases | 0 |
| Pytest reported duration | 340.62 s |
| Wrapper wall time | 340.888 s |
| Peak pytest working set | 90,103,808 bytes (85.93 MiB) |

JUnit independently confirmed 257 cases, zero failures, zero errors and three skips. The full run exercised the existing Git, Markdown, AST, retrieval and deterministic and temporal verification suites. The skipped cases require two genuine MiniLM runs and one genuine Ollama run. Coverage was unavailable. Native Windows MyPy remains blocked and was not invoked. The published Phase 08 CI MyPy result remains historical evidence for that earlier source.

[Phase 09 engineering record](ENGINEERING_METRICS.json) · [Cumulative history](../metrics/METRICS_HISTORY.csv)

## Published feature-branch CI

GitHub Actions verified commit `16acd388415d1e65154841cfaf0061ff5f8d22a4` on `feat/phase-09-requirement-extraction` with hosted Linux, CPython 3.12.13, and uv 0.12.2. Setup and the locked dependency sync passed. Ruff formatting passed for 94 files and lint passed. MyPy found no issues in 94 source files. Pytest collected 257 cases, passed 254, failed none, and skipped three. Pytest reported 14.03 seconds. The pytest workflow step took 15 seconds and the full job took 27 seconds, including setup and cleanup.

The committed checkout also passed a separate OpenAPI comparison. All 16 previous operations and their schemas were identical. The new extraction POST published the expected request and response schemas, bringing the total to 17. The normalized OpenAPI SHA-256 was `df8747a1edb8022e126896958163ccafe263c363fc365d9a3aa66bbd5226a280`. Coverage was not measured, and the real-model skips remain outside the verified scope.

[Published Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49847094063) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49847094063/job/153595941995)

## Published main-branch CI

Phase 09 was fast-forwarded from `a7525c4392909c4ec8c3f2861f92c8976485dcbe` to the approved feature commit `16acd388415d1e65154841cfaf0061ff5f8d22a4`. The published commit retained the verified source fingerprint across 97 paths and the verified dependency lock.

The main-branch run succeeded on hosted Linux with CPython 3.12.13 and uv 0.12.2. Ruff formatting passed for 94 files and lint passed. MyPy found no issues in 94 source files. Pytest collected 257 cases, with 254 passes, zero failures and three model-dependent skips. Pytest reported 11.21 seconds, its workflow step took 12 seconds, and the full job took 32 seconds including setup and cleanup. The lock sync resolved 65 packages. These timings describe this run. The main branch points to the same commit whose OpenAPI contract was verified with 17 operations.

Phase 09 is closed following successful verification of published `main`. Windows MyPy remains blocked. Coverage and genuine MiniLM and Ollama results remain unmeasured for this milestone. Phase 10 awaits review.

[Main Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49848499733) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49848499733/job/153600968475)

## Loopback demonstration

The fixture has exactly two tracked files, `pyproject.toml` and `task.py`, and no README. The manifest declares project `synthetic-task`, dependency `fastapi>=0.115`, console script `task = "task:main"`, and a Setuptools build backend with `setuptools>=61`. The source defines `main`. The second commit changes only `project.requires-python`.

```toml
[project]
name = "synthetic-task"
requires-python = ">=3.10"
dependencies = ["fastapi>=0.115"]
[project.scripts]
task = "task:main"
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"
```

The source contains `def main():` followed by an indented `pass`. The fixture used UTF-8, LF, SHA-1 Git objects, author and committer name `DeltaRAG Synthetic Fixture`, and synthetic address `fixture@example.invalid`. The dates were 2025-01-01 and 2025-01-02 at 12:00 UTC, with commit subjects `Synthetic Phase 09 snapshot 1` and `Synthetic Phase 09 snapshot 2`. The target uses `requires-python = ">=3.12"`.

The test sent this request to a real Uvicorn loopback listener:

```http
POST /api/v1/repositories/demo/analysis/requirements/extract
Content-Type: application/json

{"revision":"eb03fcb4837cf413012208e1797e0e23d4c04e07"}
```

Both requests returned HTTP 200. The following projection retains the fields that demonstrate identity and provenance.

| Resolved commit | Requirement ID | Applicability | Expected constraint | Evidence |
| --- | --- | --- | --- | --- |
| `eb03fcb4837cf413012208e1797e0e23d4c04e07` | `runtime.python` | `APPLICABLE` | `>=3.10` | `pyproject.toml`, `["project","requires-python"]` at that commit |
| `2c810baa7d5b6d3a750e04167811ee7af706a1da` | `runtime.python` | `APPLICABLE` | `>=3.12` | `pyproject.toml`, `["project","requires-python"]` at that commit |

Selected fields from the observed base response:

```json
{
  "repository_id": "demo",
  "commit_sha": "eb03fcb4837cf413012208e1797e0e23d4c04e07",
  "policy_version": "0.1.0",
  "summary": {
    "complete": true,
    "files_read": 2,
    "fact_count": 7,
    "applicable": 6,
    "not_applicable": 0,
    "unknown": 1
  }
}
```

The response policy was `0.1.0`. Each response read two blobs and included seven facts and seven requirement records. Six requirements were applicable. The configuration rule remained unknown because the example template was absent. The CLI declaration referenced `project.scripts.task`; AST corroboration located the function in the tracked `task.py`. The valid health and OpenAPI requests returned 200, and requesting a nonexistent revision returned 404. Six base responses matched exactly, and every fact citation matched its response revision. The fixture worktree remained clean.

Measured from HTTP request start through full response read. The first extraction request took **870.126 ms**. Five further requests for the same commit took **872.480, 1,042.403, 1,020.033, 1,114.185 and 1,013.833 ms**, for a median of **1,020.033 ms**. Each call uses its own extraction, and the timing includes transport, Git, parsing, policy and encoding. The provider-free server was already running. These numbers describe a single two-file fixture on one computer.

The integration fixture procedure is in [the endpoint tests](../../backend/tests/integration/test_requirement_extraction_api.py). Those tests also commit empty, incomplete and incorrect README variants, check their semantic equivalence to the original snapshot, and exercise pinned evidence after dirtying the working tree.

[API and response schema](REQUIREMENT_SCHEMA.md) · [Policy](EXTRACTION_POLICY.md)
