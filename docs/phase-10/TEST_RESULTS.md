# Phase 10 verification

Verification used native Windows x64 CPython 3.12.10 in the approved temporary environment. Only controlled synthetic repositories were used. Model opt-ins and third-party pytest plugin autoload were disabled, and model hubs were offline. No blocked MyPy or librt component was invoked locally. Hosted Linux MyPy ran on the published feature branch.

## Targeted checks

The two Phase 10 test modules and two existing Phase 09 extraction test modules passed **35 cases in 12.24 seconds**. This includes 23 new cases and 12 existing cases. The new cases cover 15 schema and alignment validation cases, two explicit comparison cases, five known agreement cases, and one two-snapshot Git CLI pilot.

Syntax compilation and imports passed. Ruff formatting passed for 101 files and lint passed. The offline uv check resolved 65 locked entries. The Git lock blob SHA-256 remains `b59351f5b66c0b3a64821817ce12a3504f42be6ec729c0a8d66996ba293e0959`. The 17-operation OpenAPI document matched the Phase 09 canonical SHA-256 `df8747a1edb8022e126896958163ccafe263c363fc365d9a3aa66bbd5226a280`. No production route or extraction behavior changed.

## Complete regression

| Measurement | Observed |
| --- | ---: |
| Collected | 280 |
| Passed | 277 |
| Failed / errors | 0 / 0 |
| Skipped | 3 |
| Pytest-reported time | 288.65 s |
| Wrapper wall time | 288.825 s |
| Peak pytest working set | 93,458,432 bytes (89.13 MiB) |

JUnit confirmed all 280 cases, zero failures, zero errors and three skips. The skips were two genuine MiniLM cases and one genuine Ollama case. Coverage was not measured. The existing Windows MyPy limitation still applies. Resource measurements are scoped to this run and the pytest process.

## Published feature-branch CI

GitHub Actions verified commit `09ebfe9526930400bb4018023defc5b9aabeeaeb` on `feat/phase-10-requirement-policy` with Linux, CPython 3.12.13 and uv 0.12.2. The locked sync resolved 65 entries. Ruff formatting passed for 101 files and lint passed. MyPy found no issues in 96 source files. Pytest collected 280 cases, passed 277, failed none and skipped three. It reported 13.67 seconds. The pytest step took 14 seconds and the full job took 27 seconds, including setup and cleanup. No independent human discovery or agreement result was produced by this run.

[Feature Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49958893710) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49958893710/job/153988929723)

## Published main-branch CI

Public `main` advanced from `01d8ece08e00e58b10bfbc88b69ded5810c22710` to the verified feature commit `09ebfe9526930400bb4018023defc5b9aabeeaeb` by fast-forward. The published commit retained the tested 104-path fingerprint, dependency lock and canonical OpenAPI contract for all 17 operations.

The main run passed on hosted Linux with CPython 3.12.13 and uv 0.12.2. Ruff formatting passed for 101 files and lint passed. MyPy found no issues in 96 source files. The locked sync resolved 65 packages. Pytest collected 280 cases, passed 277, failed none and skipped three. Pytest reported 13.68 seconds, its workflow step took 15 seconds and the full job took 27 seconds, including setup and cleanup.

Phase 10 is closed following verification of public `main`. Windows MyPy remains blocked, coverage was not measured, and independent human agreement is unmeasured. The scripted pilot remains tooling evidence. Phase 11 awaits review.

[Main Actions run](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49960800484) · [Checks job and log](https://github.com/Aradhy2005/DeltaRAG/actions/runs/49960800484/job/153995293169)

## Scripted pilot observations

One synthetic repository supplied two pinned revisions and no README. Each revision produced two blank templates and two synthetic completed packets. Reversing reference order produced identical canonical output after validation. Validation rejected an out-of-range citation at each revision. The declared CLI identity was stable. The target runtime had conflicting declarations and the dependency rule recorded uncertainty from dynamic metadata. The example configuration yielded the key without establishing its requiredness.

| Observation | Base revision | Target revision |
| --- | ---: | ---: |
| Left / right candidate counts | 2 / 2 | 2 / 3 |
| Explicit matches | 2 | 2 |
| Unmatched left / right | 0 / 0 | 0 / 1 |
| Candidate discovery Jaccard | 1.00 | 2/3 |
| Applicability raw agreement | 1.00 | 0.50 |
| Applicability kappa | undefined, chance agreement one | 0.00 |
| Applicable same-category fact pairs and exact matches | 2 / 2 | 1 / 1 |

For the base, both reviewers' scripted distributions were two applicable labels. For the target, the left distribution was one applicable and one unknown, and the right distribution was two applicable. The target exposed one applicability disagreement and one unmatched configuration candidate. These values verify the reporting mechanics. Human agreement and benchmark outcomes are unmeasured.

## Reproduction

Run from `backend/` with the approved interpreter and disposable fixture directories.

```text
python -B -m pytest -p no:cacheprovider -q -ra --tb=short --basetemp <fixtures> tests/unit/test_research_annotations.py tests/integration/test_annotation_pilot.py tests/unit/test_requirement_extraction.py tests/integration/test_requirement_extraction_api.py
ruff format --check --no-cache . ../scripts
ruff check --no-cache . ../scripts
uv lock --check --offline --no-python-downloads --python <approved-python>
```

The full suite uses the wrapper `pytest.main` with `-p no:cacheprovider -q -ra --basetemp <new-fixtures> --junitxml <run.xml>`. The wrapper measures wall time with `perf_counter` and the pytest process working set with Windows `K32GetProcessMemoryInfo`. Child processes are excluded. [Phase metrics](ENGINEERING_METRICS.json) · [Cumulative tracker](../metrics/METRICS_HISTORY.csv)
