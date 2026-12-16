# Requirements

## Phase 01

- Run a Python 3.12 API locally without credentials, an AI provider, or a database.
- Serve `GET /api/v1/health` for liveness, `GET /api/v1/info` for public release metadata, and OpenAPI at `/openapi.json`. Validate settings before serving requests.
- Require explicit HTTP(S) origins for cross-origin reads. Use safe HTTP error bodies and structured lifecycle and failure event payloads.
- Lock Python dependencies, separate runtime and development dependencies, and run formatting, lint, type, and test checks in CI.
- Provide a loopback-only PostgreSQL and pgvector development service and document the planned experiments.

## Product direction

- Accept an authorized repository and immutable base/head commit IDs. Extract structured changes and locate documentation claims across the repository.
- Compare the available head documentation against base and head code evidence. Report supported inconsistencies, references at both revisions, scope and uncertainty. Preserve human control over edits.
- Support reproducible comparative experiments across pinned snapshots, prompts, configurations and model versions.

## Security baseline

The provided Uvicorn command disables URL-bearing access logs. Event logs use fixed metadata fields and exclude request content and exception details. Configuration rejects malformed inputs and hides their values in validation errors. Public metadata is explicitly selected. Compose requires database settings from the environment or an ignored local file. Keep real credentials in an approved secret store or a private local environment and use the example values for development setup only.

Future ingestion must read repository files as untrusted bytes and avoid running hooks, builds, tests or scripts from analyzed repositories. Validate revisions and paths against authorized roots and check symlink and path traversal boundaries. Bound file sizes, subprocess and provider timeouts, and retries where you introduce those operations. Treat document text as evidence data in prompts. Keep instructions and tools controlled by the application, limit actions to authorized reads, and validate returned evidence against the relevant snapshots before reporting it.
