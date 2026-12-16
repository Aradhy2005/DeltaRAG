# Development guide

DeltaRAG development and regression testing use no Docker, Docker Compose or containerized services. The backend supports Python 3.12 only, with dependencies pinned by `backend/uv.lock`. Prefer an approved native Windows CPython 3.12 x64 runtime. The Phase 07C trial used CPython 3.12.10 for temporary local compatibility testing with synthetic repositories only. Use an approved patched runtime for production deployment. Windows Application Control blocked MyPy's `librt.internal` extension. Core application imports, the default suite and the synthetic API smoke passed independently. [Phase 07C runtime recovery](audit/phase-07c/RUNTIME_RECOVERY.md) · [Regression results](audit/phase-07c/REGRESSION_RESULTS.md)

Use approved Git and uv binaries. In a fresh shell, select a trusted Python executable and verify the import gates before creating a separate virtual environment. Keep existing environments until the replacement passes regression. The following commands assume the interpreter and any required downloads have been approved. [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)

## API in Windows PowerShell

```powershell
Set-Location .\backend
$approvedPython = Read-Host 'Path to the approved Python 3.12 executable'
& $approvedPython -I -B -c 'import sys, socket, unicodedata; assert sys.version_info[:2] == (3, 12)'
if ($LASTEXITCODE -ne 0) { throw 'Approved Python import gate failed' }
$env:UV_PROJECT_ENVIRONMENT = Join-Path $PWD '.venv\approved-312'
$env:UV_PYTHON_DOWNLOADS = 'never'
uv sync --locked --no-build --python $approvedPython
if ($LASTEXITCODE -ne 0) { throw 'Locked dependency installation failed' }
uv run --locked --no-sync uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/info
(Invoke-RestMethod http://127.0.0.1:8000/openapi.json).openapi
```

## API on approved native Linux

```sh
cd backend
approved_python=/usr/bin/python3.12
"$approved_python" -I -B -c 'import sys, socket, unicodedata; assert sys.version_info[:2] == (3, 12)' || exit 1
export UV_PROJECT_ENVIRONMENT="$PWD/.venv/approved-312"
export UV_PYTHON_DOWNLOADS=never
uv sync --locked --no-build --python "$approved_python" || exit 1
uv run --locked --no-sync uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second shell:

```sh
curl --fail http://127.0.0.1:8000/api/v1/health
curl --fail http://127.0.0.1:8000/api/v1/info
curl --fail http://127.0.0.1:8000/openapi.json
```

The liveness response is `{"status":"ok"}`. The API uses built-in settings by default. Use a private root `.env` with `uv run --locked --no-sync --env-file ../.env ...`, or export settings in the invoking shell. Keep real credentials, private paths, model caches and raw experiment data out of Git, logs and shared outputs. [Interactive API documentation](http://127.0.0.1:8000/docs)

| Setting | Default | Accepted values |
| --- | --- | --- |
| `DELTARAG_ENVIRONMENT` | `development` | `development`, `test`, `staging`, `production` |
| `DELTARAG_CORS_ORIGINS` | `[]` | JSON array of exact HTTP(S) origins, e.g. `["http://localhost:3000"]` |

## Checks

Run from `backend/` with the selected environment still configured. Use a separate unused directory inside disposable test storage for each `--basetemp`, because pytest may clear it. Leave real-model opt-in flags unset for the default run.

```sh
uv run --locked --no-sync ruff format --check --no-cache . ../scripts
uv run --locked --no-sync ruff check --no-cache . ../scripts
uv run --locked --no-sync pytest -p no:cacheprovider --collect-only
uv run --locked --no-sync pytest -p no:cacheprovider
```

To choose a fixture directory explicitly, append `--basetemp` and a fresh disposable path. Run `uv run --locked --no-sync mypy app tests ../scripts` on a runtime that permits the locked MyPy dependencies. On the Phase 07C Windows environment, record MyPy as blocked and leave Application Control in place. The `real_model` and `real_llm` tests require separately prepared local models. Genuine MiniLM and Ollama execution remains pending for this Windows baseline.

## Contribution and reproducibility

Use the current phase brief and project status to scope work. Preserve the earlier phase reports and source artifacts. Review the path manifest and staged diff before proposing a baseline commit. Keep application code, tests and dependency changes reviewable, and obtain approval for Git writes during the baseline phase. [Contributing](../CONTRIBUTING.md) · [Project status](project-status.md) · [Phase 07C manifest](audit/phase-07c/FINAL_STAGING_MANIFEST.md)

Record the source fingerprint, commit, runtime and lock versions, test commands, conditions and actual results. Keep declared test definitions separate from collected, passing, failing and skipped cases. Report unmeasured metrics as unavailable. Record pinned repository and model revisions and preserve fixture and evaluation provenance. Use the research specification as the design reference and keep private research artifacts outside the repository. [Research specification](research/RESEARCH_SPECIFICATION.md)

The sections below retain phase-specific demonstration commands and paths for historical comparison. Use the approved runtime and isolated setup above in current runs. The older managed-interpreter and `PYTHONPATH` examples describe earlier verification environments. They do not resolve the current MyPy block. Model weights and real-model test setup require separate approval when downloads or additional software are needed.

## Local Git demonstration

Install Git 2.29 or later and put `git` on `PATH`. The demo creates two actual commits in a new directory. It is synthetic fixture data for exercising the API. The setup script refuses an existing destination and never writes to the DeltaRAG Git history.

From the DeltaRAG checkout root in PowerShell:

```powershell
New-Item -ItemType Directory -Force .\demo_repos | Out-Null
uv run --project backend --locked --no-sync python .\scripts\create_demo_repository.py .\demo_repos\token-expiry
if ($LASTEXITCODE -ne 0) { throw 'Demo fixture was not created.' }
$fixture = (Resolve-Path .\demo_repos\token-expiry).Path
$env:DELTARAG_ENVIRONMENT = 'development'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{ demo = $fixture } | ConvertTo-Json -Compress
Set-Location .\backend
uv run --locked --no-sync uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Earlier phases used the following machine-specific interpreter and package paths. For current runs, use the approved environment setup above. This historical command is preserved for reproducing the earlier record:

```powershell
$python312 = $approvedPython
$env:PYTHONPATH = "$PWD\.venv\phase03\Lib\site-packages"
& $python312 -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second PowerShell window:

```powershell
$repository = 'http://127.0.0.1:8000/api/v1/repositories/demo'
(Invoke-RestMethod "$repository/commits?limit=2").commits | Format-Table short_sha,timestamp,subject
$comparison = Invoke-RestMethod "$repository/compare" -Method Post -ContentType 'application/json' -Body '{"base_revision":"base","head_revision":"updated"}'
$comparison.summary
$comparison.files | Select-Object status,old_path,new_path,added_lines,removed_lines
Invoke-RestMethod "$repository/file?revision=base&path=config%2Fauth.py"
Invoke-RestMethod "$repository/file?revision=updated&path=config%2Fauth.py"
```

To run the full test suite from the checkout root:

```powershell
Set-Location .\backend
uv run --locked pytest
```

On the verification workstation, set `$python312` and `PYTHONPATH` as above and run `& $python312 -m pytest` in a PowerShell session with local loopback access. The locked pure-Python MyPy wheel is in `.venv\mypy-pure` on this workstation. To use it, prepend that directory to `PYTHONPATH` and run `& $python312 -m mypy app tests ../scripts`.

### Repository API

| Request | Returns |
| --- | --- |
| `GET /api/v1/repositories` | Configured IDs and repository names |
| `GET /api/v1/repositories/{repository_id}` | HEAD commit, branch, detached and history status |
| `GET /api/v1/repositories/{repository_id}/commits` | Commits reachable from `revision`, default `HEAD`. `limit` is 1–100. |
| `GET /api/v1/repositories/{repository_id}/files` | Tracked entries at `revision`, including special-object metadata. Use `offset` and `limit` (1–200). Reuse the returned `commit_sha` when requesting the next page. |
| `GET /api/v1/repositories/{repository_id}/file` | Snapshot file metadata and eligible UTF-8 text. Supply `path`, optional `revision`, and optional inclusive `start_line`/`end_line`. |
| `POST /api/v1/repositories/{repository_id}/compare` | File changes and line-numbered hunks for `base_revision` and `head_revision`. |

Repository IDs are lowercase ASCII identifiers (letters, digits, underscores and hyphens, starting with a letter or digit). Configure absolute local roots in `DELTARAG_REPOSITORIES`. The routes exist only when explicitly enabled in `development` or `test`. Keep this API on loopback. Anyone with access to the enabled API can read eligible committed source and commit subjects from its configured repositories.

Per Git command, DeltaRAG allows five seconds, 4 MiB of standard output and up to 64 KiB of error output. It scans at most 100,000 metadata entries per repository opening. Snapshot files are limited to 256 KiB and explicit line ranges to 1,000 lines. A comparison permits up to 200 changed paths before rename detection. Detailed output is limited to 512 KiB and 10,000 patch lines. Skipped files carry explicit statuses. The engine rejects linked worktrees, bare repositories, alternate object stores, and Git config includes. It skips Git submodules and symlink contents, treats non-UTF-8 data as binary, and requires UTF-8 Git paths. Shallow history can only return available commits.

## Version-aware documentation ingestion

Use the existing Phase 02 `demo_repos\phase02-verification` fixture. If your demo directory has another name, set `$fixture` to that path. Ingestion reads committed blobs and leaves the fixture untouched.

```powershell
$repoRoot = git rev-parse --show-toplevel
Set-Location $repoRoot
$fixture = (Resolve-Path .\demo_repos\phase02-verification -ErrorAction Stop).Path
$env:DELTARAG_ENVIRONMENT = 'development'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{ demo = $fixture } | ConvertTo-Json -Compress
Set-Location .\backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Use the managed CPython command from the previous section on the verification workstation when Application Control blocks the launcher. In a second PowerShell window:

```powershell
$ingest = 'http://127.0.0.1:8000/api/v1/repositories/demo/documentation/ingest'
$base = Invoke-RestMethod $ingest -Method Post -ContentType 'application/json' -Body '{"revision":"base","strategy":"SECTION_AWARE"}'
$head = Invoke-RestMethod $ingest -Method Post -ContentType 'application/json' -Body '{"revision":"updated","strategy":"SECTION_AWARE"}'
$base.summary
$head.summary
$base.chunks + $head.chunks | Where-Object path -eq 'docs/authentication.md' | Format-List commit_sha,path,start_line,end_line,source_content,content_hash,chunk_id
Invoke-RestMethod $ingest -Method Post -ContentType 'application/json' -Body '{"revision":"updated","strategy":"FIXED_SIZE"}'
```

Run all quality checks from the checkout root:

```powershell
$repoRoot = git rev-parse --show-toplevel
Set-Location (Join-Path $repoRoot 'backend')
uv lock --check --offline
uv run --locked ruff format --check . ../scripts
uv run --locked ruff check . ../scripts
uv run --locked mypy app tests ../scripts
uv run --locked pytest
```

On the verification workstation, the installed Python and package files can run the checks directly if Windows Application Control blocks the virtual environment launcher. Run these commands from a fresh PowerShell window:

```powershell
$repoRoot = git rev-parse --show-toplevel
Set-Location (Join-Path $repoRoot 'backend')
$python312 = $approvedPython
$env:UV_CACHE_DIR = Join-Path $repoRoot '.uv-cache'
$env:UV_PROJECT_ENVIRONMENT = "$PWD\.venv\phase03-lock-check"
$env:PYTHONPATH = "$PWD\.venv\mypy-pure;$PWD\.venv\phase03\Lib\site-packages"
uv lock --check --offline --python $python312
& $python312 -m ruff format --check . ../scripts
& $python312 -m ruff check . ../scripts
& $python312 -m mypy app tests ../scripts
& $python312 -m pytest
```

### Ingestion controls

Use `revision`, `strategy`, `chunking`, `limits`, and `excluded_directories` in the request. The default strategy is `SECTION_AWARE`. `chunking` accepts `target_chars` (1,200), `max_chars` (2,000), and `overlap_chars` (150). The target may not exceed the maximum and overlap may not exceed half of the target. These sizes count Unicode characters in the source excerpt. Retrieval prefixes and JSON overhead count toward the separate response budget.

| Limit | Default | Maximum |
| --- | ---: | ---: |
| `max_documents` | 100 | 200 |
| `max_file_bytes` | 128 KiB | 256 KiB |
| `max_source_bytes` | 512 KiB | 2 MiB |
| `max_chunks` | 256 | 512 |
| `max_response_bytes` | 256 KiB | 1 MiB |

`excluded_directories` matches directory names case-insensitively at any depth. It defaults to `node_modules`, `vendor`, `build`, `dist`, `_build`, `generated`, and `.venv`. Pass an empty array to include those names. The Git tree remains subject to the existing Git output cap. The parser limits each file to 8,192 lines, 512 sections, and heading labels of up to 256 characters. It retains up to 2,048 sections across an ingest.

`summary.complete` describes document processing. Unsupported and excluded documents are counted as expected skips. Resource and provenance omissions set this flag to false. `preview_complete` tells you whether the HTTP response contains every generated chunk. `skip_details_complete` tells you whether it contains every skip record. The service samples at most 50 skip paths and the response byte limit can reduce that sample further. Counts reflect the entire bounded tree. Ingestion processes Markdown as text. It never fetches links, resolves remote includes, renders HTML, or executes code examples.

## Structured Python change analysis

Use the existing `demo_repos\phase02-verification` synthetic repository. Set the authorization in a PowerShell window and start the backend:

```powershell
$repoRoot = git rev-parse --show-toplevel
Set-Location $repoRoot
$fixture = (Resolve-Path .\demo_repos\phase02-verification -ErrorAction Stop).Path
$env:DELTARAG_ENVIRONMENT = 'development'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{ demo = $fixture } | ConvertTo-Json -Compress
Set-Location .\backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

On the verification workstation, use the managed CPython startup command above if Windows Application Control blocks the virtual environment launcher. Phase 04 uses the same packages as Phase 03.

In a second PowerShell window, run the analysis and inspect the version-specific evidence:

```powershell
$uri = 'http://127.0.0.1:8000/api/v1/repositories/demo/changes/analyze'
$body = @{ base_revision = 'base'; head_revision = 'updated' } | ConvertTo-Json
$result = Invoke-RestMethod $uri -Method Post -ContentType 'application/json' -Body $body
$result.summary
$result.changes | Where-Object symbol -eq 'TOKEN_EXPIRY_MINUTES' | ConvertTo-Json -Depth 8
```

The endpoint accepts `base_revision`, `head_revision`, and optional `limits`. It shares Git comparison's authorization and read-only limits. The AST stage adds the following controls:

| Limit | Default | Maximum |
| --- | ---: | ---: |
| `max_files` | 60 | 200 |
| `max_file_bytes` | 128 KiB per side | 256 KiB per side |
| `max_source_bytes` | 512 KiB across AST inputs | 2 MiB across AST inputs |
| `max_ast_nodes` | 12,000 per source side | 24,000 per source side |
| `max_symbols` | 1,200 across both revisions | 3,000 across both revisions |
| `max_changes` | 256 | 512 |
| `max_response_bytes` | 256 KiB | 1 MiB |

The parser also bounds token nesting, AST depth and tokens per logical statement. Excerpts are limited to 8 KiB, displayed properties to 2 KiB, and each change retains at most 24 overlapping hunk references. Excerpt omissions retain coordinates and content hashes and appear in the record's limitations. Oversized or malformed files and unsupported languages appear in file diagnostics. The AST stage keeps the old and new sides together and reports a skip when either required side fails to parse.

`summary.complete` describes structural analysis. `preview_complete` and `file_details_complete` describe whether the HTTP body contains all records and file diagnostics. Git enumeration failures return the existing repository errors. The analyzer reports AST observations, including unclassified changes. The [analysis methodology](algorithms.md#implemented-python-structural-analysis) explains the limits of those observations.

Use the existing [quality check commands](#version-aware-documentation-ingestion). To check the lock offline in the managed-CPython workaround, any fresh `UV_PROJECT_ENVIRONMENT` path may be used. The verified packages are in `.venv\phase03`.

## Deterministic documentation impact baseline

The B0 demonstration uses the existing Phase 02 fixture and a separate synthetic Git repository covering cases A through G. From the project root in PowerShell:

```powershell
$repoRoot = git rev-parse --show-toplevel
Set-Location $repoRoot
New-Item -ItemType Directory -Force .\demo_repos | Out-Null
uv run --project backend --locked python .\scripts\create_baseline_demo.py .\demo_repos\baseline-scenarios
if ($LASTEXITCODE -ne 0) { throw 'Choose a new fixture path or reuse an existing baseline-scenarios fixture.' }
$demo = (Resolve-Path .\demo_repos\phase02-verification -ErrorAction Stop).Path
$scenarios = (Resolve-Path .\demo_repos\baseline-scenarios -ErrorAction Stop).Path
$env:DELTARAG_ENVIRONMENT = 'development'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{ demo = $demo; scenarios = $scenarios } | ConvertTo-Json -Compress
Set-Location .\backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

The fixture script only creates a new repository. Repeat the verification against the existing `baseline-scenarios` fixture by starting at `$demo` in the commands above. On the verification workstation, use the managed CPython command in the [documentation ingestion guide](#version-aware-documentation-ingestion) if Windows Application Control blocks the launcher. B0 uses the same locked environment.

In a second PowerShell window:

```powershell
$root = 'http://127.0.0.1:8000/api/v1/repositories'
$revisions = @{ base_revision = 'base'; head_revision = 'updated' } | ConvertTo-Json
$original = Invoke-RestMethod "$root/demo/analysis/baseline" -Method Post -ContentType 'application/json' -Body $revisions
$original.summary
$original.unmatched | Where-Object qualified_symbol -eq 'TOKEN_EXPIRY_MINUTES'
$result = Invoke-RestMethod "$root/scenarios/analysis/baseline" -Method Post -ContentType 'application/json' -Body $revisions
$result.summary
$result.candidates | ForEach-Object { "$($_.documentation.path) $($_.qualified_symbol) $($_.classification)" }
$result.findings | ForEach-Object { "$($_.documentation.path) $($_.classification) $($_.documentation.text)" }
```

Use `configuration.evaluate_rules = false` to run reference localization alone. `configuration.analysis` and `configuration.ingestion` accept the existing upstream limits, and `configuration.chunking` controls head section-aware chunking. Only the B0 response byte limit controls this endpoint's preview. Timing includes preparation, source analysis, documentation ingestion, and matching.

| B0 limit | Default | Maximum |
| --- | ---: | ---: |
| `max_references` | 1,200 | 4,096 |
| `max_comparisons` | 20,000 | 100,000 |
| `max_candidates_per_change` | 12 | 32 |
| `max_candidates` | 256 | 512 |
| `max_findings` | 128 | 256 |
| `max_response_bytes` | 256 KiB | 1 MiB |

The comparison limit bounds both indexed postings and the number of reference-occurrence evaluations. Each candidate retains up to 12 distinct match spans. `summary` reports source, documentation, matching, and rule completeness separately. `preview_complete` describes response truncation. The preview keeps candidates first, then findings, then unmatched records as space permits. Run the existing [quality checks](#version-aware-documentation-ingestion) with the same locked packages.

| Synthetic case | Intended behavior |
| --- | --- |
| A. Explicit old integer | Reference candidate and potential outdated literal |
| B. Semantic-only wording | No forced candidate |
| C. Updated integer | Reference candidate with no outdated-literal finding |
| D. Unrelated description | No candidate |
| E. Explicit removed function | Reference candidate and potential outdated reference |
| F. Internal body edit | Reference candidate with no rule finding |
| G. Unrelated integer | No candidate |

These fixtures are implementation checks. Production-like accuracy estimates need the independent labeled evaluation defined in the [experimental protocol](../research/methodology/experimental-protocol.md).
## Version-aware retrieval

Use the original Phase 02 and Phase 05 verification repositories as they are. These commands do not regenerate them. Run from the project root, then leave the API running on loopback.

~~~powershell
$env:DELTARAG_ENVIRONMENT = 'development'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{
    demo = (Resolve-Path .\demo_repos\phase02-verification).Path
    scenarios = (Resolve-Path .\demo_repos\phase05-b0-verification).Path
} | ConvertTo-Json -Compress

Set-Location .\backend
uv python install 3.12
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

For semantic or hybrid modes, install the optional CPU stack and prepare the pinned model explicitly from `backend` before starting the server. Use regular HTTPS if the optional Hugging Face Xet transport cannot run. The cache is the ignored project-root `model_cache/`. Application startup and API requests never download weights. Inference uses the model entirely locally.

~~~powershell
uv sync --locked --extra embeddings
$env:HF_HUB_DISABLE_XET = '1'
uv run --locked --extra embeddings python -m app.providers.sentence_transformers --prepare
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --locked --extra embeddings uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

If Windows blocks the virtual-environment launcher, keep security settings intact and use the approved managed CPython. Select the installed site-packages directory that contains the locked dependencies. On the verification workstation those paths were:

~~~powershell
$phasePython = $approvedPython
$env:PYTHONPATH = (Resolve-Path .\.venv\phase06\Lib\site-packages).Path
& $phasePython -m app.providers.sentence_transformers --prepare
& $phasePython -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

The managed interpreter addresses launcher policy. Native package restrictions may still prevent local model initialization. The API returns `503 embedding_unavailable` in that case. Use a host where the approved CPU dependencies can import for real-model verification. A busy embedding slot returns `503 embedding_busy`, a long query returns `422 embedding_input_error`, and inference or vector validation failures return `502 embedding_failure`. Models and cache paths cannot be chosen by HTTP callers.

From a second window, use the predeclared query and each fixture's full head SHA for all three modes:

~~~powershell
$baseUrl = 'http://127.0.0.1:8000/api/v1/repositories'
$query = 'Authentication token expiration duration changed from 60 to 15 minutes'
$heads = [ordered]@{
    demo = '3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5'
    scenarios = '1e1f1cefb40fba148841fe52a74726310f3d32b1'
}
foreach ($id in $heads.Keys) {
    foreach ($mode in 'LEXICAL','SEMANTIC','HYBRID') {
        $body = @{ revision=$heads[$id]; query=$query; mode=$mode; top_k=5 } |
            ConvertTo-Json -Compress
        $result = Invoke-WebRequest "$baseUrl/$id/retrieval/search" -Method Post `
            -ContentType 'application/json' -Body $body -SkipHttpErrorCheck
        $data = $result.Content | ConvertFrom-Json
        "$id $mode HTTP $($result.StatusCode)"
        if ($result.StatusCode -ne 200) { $data.error; continue }
        $data.summary
        $data.model
        $data.hits | Format-Table rank,path,lexical_rank,lexical_score,semantic_rank,semantic_score,rrf_rank,rrf_score
    }
}
~~~

`POST /api/v1/repositories/{repository_id}/retrieval/search` defaults to `LEXICAL` and `top_k=5`. Query length is 1–4096 characters after trimming. The semantic provider enforces its 256-token input limit including special tokens. The result includes the effective configuration, pinned commit, corpus ID, model metadata where applicable, separated initialization/indexing/search timings, and ranked historical evidence. `summary.returned_hits` counts the records before HTTP preview trimming. `preview_complete` describes HTTP delivery, while ingestion and indexing status describe the corpus used for search.

The defaults cap each retrieval corpus at 256 chunks, 512,000 embedded characters and 1,024 subdivisions, with batches of 16 and response size of 256 KiB. Lexical and semantic depths default to 100 each. Operators can set `DELTARAG_EMBEDDING_CONCURRENCY` from 1 to 4 for admitted semantic sessions per process, with a default of 1. The shared model serializes tokenizer and encode calls to protect mutable tokenizer settings. Indices are request-local and rebuilt between calls. `model_was_loaded` describes reuse of the loaded model instance only.

Run the complete default offline suite and then the separate real-model integration check:

~~~powershell
uv run --locked pytest
$env:DELTARAG_TEST_REAL_MODEL = '1'
uv run --locked --extra embeddings pytest -m real_model
Remove-Item Env:\DELTARAG_TEST_REAL_MODEL
~~~

With a blocked launcher, use `& $phasePython -m pytest` and `& $phasePython -m pytest -m real_model` against the corresponding installed site-packages. Default tests never prepare or download a model. Setting `DELTARAG_TEST_REAL_MODEL=1` makes initialization failure fail the selected real integration test. Reference rankings are retrieval candidates for review. See [ranking methods and limits](algorithms.md#implemented-version-aware-retrieval).

## Structured change-aware retrieval

Start the opt-in repository API using the setup for [version-aware retrieval](#version-aware-retrieval). Send base and head with a strategy and mode. The application builds the query from pinned Git evidence.

~~~powershell
$body = @{
    base_revision = '5709cfea477aab322b288e9338ad6a54f801a4b1'
    head_revision = '1e1f1cefb40fba148841fe52a74726310f3d32b1'
    query_strategy = 'STRUCTURED_DELTA'
    retrieval_mode = 'LEXICAL'
    top_k = 5
} | ConvertTo-Json -Compress
$result = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/repositories/scenarios/analysis/deltarag' `
    -Method Post -ContentType 'application/json' -Body $body
$result.summary
$result.queries | Format-List change_id,query_id,text,omitted_fields
$result.candidates | Format-Table change_id,chunk_id,rank,lexical_score,semantic_score,rrf_score
$result.documents | Format-Table chunk_id,path,start_line,end_line
~~~

Join candidate `change_id` to `changes`, `query_ids` to `queries`, and `chunk_id` to `documents`. The source records contain both historical sides and documentation records hold the exact head excerpt. A typed unmatched or limited outcome explains why an observed change received no or reduced output. `summary.complete` describes processing, `preview_complete` describes delivered change groups, and `file_analysis_preview_complete` describes delivered per-file issues. Use `configuration.max_response_bytes` to set the Phase 07 HTTP budget.

### PowerShell demonstration with base dependencies

From the checkout root:

~~~powershell
Set-Location .\backend
uv sync --locked
$env:PYTHONPATH = (Get-Location).Path
uv run --locked python ../scripts/run_change_query_demo.py --lexical-only |
    Set-Content -LiteralPath (Join-Path $env:TEMP 'deltarag-phase07-windows.json') -Encoding utf8
uv run --locked pytest
~~~

On the verification workstation the approved managed CPython and previously synced base environment substituted for the blocked virtual-environment launcher:

~~~powershell
$phasePython = $approvedPython
$phasePackages = (Resolve-Path .\.venv\phase06-base\Lib\site-packages).Path
$env:PYTHONPATH = "$(Get-Location);$phasePackages"
& $phasePython -B ../scripts/run_change_query_demo.py --lexical-only |
    Set-Content -LiteralPath (Join-Path $env:TEMP 'deltarag-phase07-windows.json') -Encoding utf8
& $phasePython -B -m pytest -q
~~~

The Windows run covers Q0, structured lexical mode, B0, and earlier API regressions. It leaves both existing fixtures intact. The base-only runtime responds to dense requests with `503 embedding_unavailable`.

### Linux CPU demonstration with the prepared model

From the checkout root on an approved Linux host:

~~~sh
cd backend
uv sync --locked --extra embeddings
HF_HUB_DISABLE_XET=1 uv run --locked --extra embeddings \
  python -m app.providers.sentence_transformers --prepare
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
PYTHONPATH="$PWD" uv run --locked --extra embeddings \
  python -B ../scripts/run_change_query_demo.py > /tmp/deltarag-phase07-linux.json
DELTARAG_TEST_REAL_MODEL=1 uv run --locked --extra embeddings pytest -m real_model
uv run --locked pytest
~~~

The script executes Q0–Q3 against both recorded revision pairs, checks the existing API and B0 endpoints, and checks fixture worktree/ref state before and after. Q2 and Q3 differ only in the query representation and use the same pinned model, corpus and retrieval settings. See the [Phase 07 execution record](../research/experiments/phase07-change-query-demonstration.md) for the exact queries, rankings and measured timings.

## Temporal verification

The verification API uses a separately prepared local Ollama model. The example tag `qwen2.5:3b` is a 1.9 GB Q4_K_M download. Prepare a model only in an approved environment. The DeltaRAG application never pulls models. Bind Ollama to loopback and configure local-only mode before running it. [Ollama local-only setting](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) · [Example model package](https://ollama.com/library/qwen2.5:3b)

PowerShell commands for a host with an approved Ollama installation:

~~~powershell
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama serve
~~~

If the model is absent, its approved one-time preparation command in another window is `ollama pull qwen2.5:3b`. Start DeltaRAG separately once Ollama lists the installed model:

~~~powershell
$env:DELTARAG_LLM_PROVIDER = 'ollama'
$env:DELTARAG_LLM_MODEL = 'qwen2.5:3b'
$env:DELTARAG_LLM_ENDPOINT = 'http://127.0.0.1:11434'
$env:DELTARAG_REPOSITORY_API_ENABLED = 'true'
$env:DELTARAG_REPOSITORIES = @{
    verification = (Resolve-Path .\demo_repos\phase08-verification).Path
} | ConvertTo-Json -Compress
Set-Location backend
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
~~~

Use the optional embedding installation and prepared MiniLM cache from [Phase 06](#version-aware-retrieval) when starting the API for semantic or hybrid retrieval. BM25 is available in the base installation. On the managed Windows verification host, the existing `.venv\phase06-base\Lib\site-packages` can be placed on `PYTHONPATH` and `python -m uvicorn` run with approved managed CPython if the virtual-environment launcher is blocked.

~~~powershell
$request = @{
    base_revision = '8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f'
    head_revision = 'd3ad6a912d6ee51832fbf668986a9aaa79fc7873'
    query_strategy = 'UNSTRUCTURED_DELTA'
    retrieval_mode = 'LEXICAL'
    verification_mode = 'TEMPORAL'
    top_k = 5
} | ConvertTo-Json -Compress
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/repositories/verification/analysis/verify' `
    -Method Post -ContentType 'application/json' -Body $request
~~~

`POST /analysis/verify/oracle` additionally requires `selections` containing `change_id` and `chunk_id` values from the pinned analysis and pinned head ingest. All IDs are independently checked. The diagnostic deliberately bypasses ranking. `END_TO_END` and `ORACLE_CANDIDATES` label the reports. `HEAD_ONLY` performs a head judgment without a temporal label. Use `verification.max_response_bytes` to cap the HTTP preview and `verification.max_evidence_bytes` to cap code text per side. `summary.complete` tracks processing and `preview_complete` tracks delivery. Missing Ollama or weights produces `503 llm_unavailable`.

Linux synthetic demonstration from the project root:

~~~sh
cd backend
uv sync --locked --extra embeddings
export PYTHONPATH="$PWD"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export DELTARAG_LLM_PROVIDER=ollama DELTARAG_LLM_MODEL=qwen2.5:3b
export DELTARAG_LLM_ENDPOINT=http://127.0.0.1:11434
# Create only if this fixture directory does not already exist.
uv run --locked python ../scripts/create_verification_demo.py ../demo_repos/phase08-verification
base=$(git -C ../demo_repos/phase08-verification rev-parse refs/heads/base)
head=$(git -C ../demo_repos/phase08-verification rev-parse refs/heads/updated)
uv run --locked --extra embeddings python ../scripts/run_temporal_verification_demo.py \
  --variant oracle --base "$base" --head "$head" --record-raw \
  > /tmp/deltarag-phase08-oracle.json
uv run --locked --extra embeddings python ../scripts/run_temporal_verification_demo.py \
  --variant D2 --base "$base" --head "$head" --record-raw \
  > /tmp/deltarag-phase08-d2.json
DELTARAG_TEST_REAL_LLM=1 uv run --locked --extra embeddings pytest -m real_llm
~~~

Run the local-only Ollama server separately on Linux with `OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve`. Use the same two pinned commits and `--variant B1`, `B3`, `B4` or `D1` to select a head-only configuration. The raw-output flag is for this synthetic fixture and keeps individual successful responses in the local JSON. Regular API requests return validated findings rather than verbatim model payloads. See the [Phase 08 execution record](../research/experiments/phase08-temporal-verification-demonstration.md) for actual execution status.
