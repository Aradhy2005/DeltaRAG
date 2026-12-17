# Phase 11 verification and synthetic demonstration

Local verification used the approved native Windows x64 CPython 3.12.10 runtime, controlled synthetic Git fixtures and offline model settings. No blocked Windows MyPy or librt components ran. Hosted Linux verified MyPy and the default regression on the published feature branch.

The final focused run of the Phase 11 tests and the existing extraction and deterministic verification modules passed 66 cases in 54.59 seconds. It included 20 new cases and 46 existing cases. The applicability matrix tests cover 15 discovered-ID state pairs, with no record for the sixteenth when both IDs are absent. The tests also vary incomplete discovery, category and rule compatibility, duplicates, normalized facts, ordering, evidence-only moves, same-revision comparisons, reversed revisions and explicit response status.

Ruff formatting and lint passed across the current tree. The offline lock check resolved 65 entries, and the Git lock SHA-256 is `b59351f5b66c0b3a64821817ce12a3504f42be6ec729c0a8d66996ba293e0959`. Syntax compilation and imports passed. The existing 17 OpenAPI operation definitions and component schemas matched the published Phase 10 baseline structurally. The new endpoint brings the total to 18.

## Complete regression

| Measurement | Observed |
| --- | ---: |
| Collected | 300 |
| Passed | 297 |
| Failed / errors | 0 / 0 |
| Skipped | 3 |
| Pytest-reported time | 604.20 s |
| Wrapper wall time | 604.469 s |
| Peak pytest working set | 93,085,696 bytes (88.77 MiB) |

JUnit agreed on 300 cases, zero failures, zero errors and three skips. It reported 603.887 seconds. The skips were two genuine MiniLM cases and one genuine Ollama case. Coverage was not measured. The focused checks and loopback smoke overlapped this full run. These resource and timing figures describe this Windows trial.

## Published feature-branch CI

GitHub Actions verified commit `31a751084f70602cc73dedb342013f2dbe8388f2` on `feat/phase-11-vdrd` using hosted Linux, CPython 3.12.13 and uv 0.12.2. The locked sync resolved 65 entries. Ruff reported 108 formatted files and passed lint. MyPy found no issues in 103 source files. Pytest collected 300 cases and reported 297 passes, zero failures and three skips in 13.38 seconds. The pytest workflow step took 14 seconds and the job took 24 seconds, including setup and cleanup. The default suite and the separate scalability benchmark use synthetic fixtures. Independent empirical effectiveness remains unmeasured.

[Feature Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/50066771359) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/50066771359/job/154351455476)

## Published main-branch CI

Public `main` advanced by fast-forward from `ee47b0a7a3bc5fd69afcbf67749fb42f9193a244` to the approved feature commit `31a751084f70602cc73dedb342013f2dbe8388f2`. The published commit retained the verified 111-path fingerprint, dependency lock, all 17 prior API contracts and the VDRD endpoint contract.

The main run passed on hosted Linux with CPython 3.12.13 and uv 0.12.2. The locked sync resolved 65 entries. Ruff passed formatting for 108 files and lint passed. MyPy found no issues in 103 source files. Pytest collected 300 cases, passed 297, failed none and skipped three. It reported 16.49 seconds. Its workflow step took 17 seconds and the full job took 32 seconds, including setup and cleanup.

The synthetic benchmark data and methodology remain in the [scalability benchmark](SCALABILITY_BENCHMARK.md). Independent empirical effectiveness remains unmeasured. Windows MyPy and the genuine model and coverage limitations remain documented. Phase 12 awaits review.

[Main Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/50067796009) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/50067796009/job/154355011616)

## Loopback demonstration

The demo created one Git repository with no README using the manifest in [the integration test](../../backend/tests/integration/test_vdrd_api.py) and `tool.py` containing a top-level `main` function. The base declares `>=3.10`, the `old` and `stable` console names, a runtime dependency and Setuptools prerequisites. The target declares `>=3.12`, replaces `old` with `new`, and adds an unsupported `.env.template` with a synthetic test value. The repository commits use UTF-8 LF, SHA-1, synthetic author and committer `DeltaRAG Synthetic Fixture` with address `fixture@example.invalid`, dates 2025-01-01 and 2025-01-02 at 12:00 UTC, and subjects `Synthetic VDRD base` and `Synthetic VDRD target`.

```http
POST /api/v1/repositories/demo/analysis/requirements/diff
Content-Type: application/json

{"base_revision":"4aee2967c6ddbe62099bf13398df387c785f2234","target_revision":"7fe28eb4672b8c1e40f1eb9937768ba3c398cf4c"}
```

The endpoint returned HTTP 200 with the following selected values. `base_commit_sha` and `target_commit_sha` in the projection represent `base.commit_sha` and `target.commit_sha` in the actual response.

```json
{
  "repository_id": "demo",
  "policy_version": "0.1.0",
  "base_commit_sha": "4aee2967c6ddbe62099bf13398df387c785f2234",
  "target_commit_sha": "7fe28eb4672b8c1e40f1eb9937768ba3c398cf4c",
  "counts": {
    "added": 1,
    "removed": 1,
    "modified": 1,
    "unchanged": 5,
    "unresolved": 1,
    "excluded_non_applicable": 0
  },
  "selected_record": {
    "requirement_id": "runtime.python",
    "status": "RESOLVED",
    "evolution": "MODIFIED",
    "changed_fact_components": [
      {
        "scope": null,
        "name": "python",
        "components": [
          "constraint"
        ]
      }
    ]
  }
}
```

| Requirement | Result | Evidence or interpretation |
| --- | --- | --- |
| `cli.new` | ADDED | The base manifest and closed console scope establish absence. The target declaration names `new`. |
| `cli.old` | REMOVED | The base declaration names `old`. The target manifest and closed console scope establish absence. |
| `runtime.python` | MODIFIED | `pyproject.toml` at each pinned SHA cites `["project","requires-python"]`. The base value is `>=3.10` and the target value is `>=3.12`. |
| `cli.stable` and four other IDs | UNCHANGED | Both revisions report the same normalized facts for stable CLI, project, build prerequisites and dependency scopes. |
| `configuration.env` | UNRESOLVED | Base discovery lacks configuration evidence. The target diagnostic identifies unsupported `.env.template`. The response did not expose the value. |

Four successive responses matched exactly on the final API. The first extraction and comparison took 2611.066 ms. The next three took 2832.554, 2603.631, 2448.173 ms, with median 2603.631 ms. The server was already running. These times include loopback transport, Git, both extractions, comparison and response serialization. The synthetic Windows regression was active during this smoke. They are separate from the pure benchmark.

## Reproduction

From `backend/` with the approved runtime, use a fresh disposable `--basetemp` for each command. Leave genuine model opt-ins unset and keep model hubs offline.

```text
python -B -m pytest -p no:cacheprovider -q -ra --basetemp <new-fixtures> tests/unit/test_vdrd.py tests/integration/test_vdrd_api.py tests/unit/test_requirement_extraction.py tests/integration/test_requirement_extraction_api.py tests/unit/test_deterministic_claims.py tests/integration/test_deterministic_verification.py
ruff format --check --no-cache . ../scripts
ruff check --no-cache . ../scripts
uv lock --check --offline --no-python-downloads --python <approved-python>
```

The complete suite runs `pytest.main` with `-p no:cacheprovider -q -ra`, fresh fixture storage and JUnit output. The wrapper measures wall time and process peak working set with Windows `K32GetProcessMemoryInfo`. Child processes are excluded.

[Phase metrics](ENGINEERING_METRICS.json) · [Scalability](SCALABILITY_BENCHMARK.md)
