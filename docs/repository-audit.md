# Repository audit

Audited before Phase 01 changes. The branch was `main`, with a clean working tree at `a8f05b4` and no ahead/behind difference against the local `origin/main` reference. The root `README.md` was the sole tracked file. `backend/`, `dataset/`, `docs/`, and `tests/` contained only empty directories. No engineering instructions, dependency manifests, analysis report, literature records, or labeled dataset were present in the checkout or in the inspected Git history. The README defined the research problem, workflow, baseline comparison, and initial evaluation goals.

## Historical proof of concept

Commit `830ff25` contains two Python prototypes and two sets of sample Markdown:

| Historical path | What it contains | Reuse assessment |
| --- | --- | --- |
| `backend/git/history.py` | Git CLI calls for history, changed-file names, and content at a commit | Reuse the Git object access approach. Use explicit revision and path validation, timeouts, and typed results before integrating it. |
| `backend/ingestion/ingest.py` | Markdown loading, 500-character chunking, and writes to a local ChromaDB collection | Reuse the ingestion sketch as a test reference. Heading-aware chunking, stable source spans and IDs, and repeatable indexing remain open. |
| `backend/data/dummy_docs/`, `test_repo/docs/` | Sample API, authentication, and troubleshooting text | Suitable as fixture candidates. The API guide differs on token lifetime between the two sets. The files supply no labeled historical benchmark. |

Commit `a8f05b4` deliberately reset the checkout and removed these files. The prototypes and samples remain accessible through Git history. For example, run `git show 830ff25:backend/git/history.py` or list the samples with `git ls-tree -r --name-only 830ff25`. The audit inspected their source and examples without running the historical scripts.

## Tooling at audit

| Tool | Observation |
| --- | --- |
| PowerShell | 7.6.9 |
| Python | Default `python` and `py` were unusable Windows app aliases. The Python Install Manager contained 3.14. A separate uv-managed CPython 3.12.13 installation worked when invoked by its full path. |
| Git | 2.55.0.windows.3 |
| uv | 0.12.2 |
| Node.js | 24.18.0 |
| Docker | CLI 29.9.3 and Compose 5.7.0. Docker Engine did not respond on either configured Windows named pipe during the audit. |

The checkout lacked a runnable package, API boundary, typed settings, dependency locking, tests, CI, database development configuration, and a versioned research protocol. The earlier README proposed ChromaDB. The Phase 01 brief selects PostgreSQL with pgvector for the planned persistence layer.
