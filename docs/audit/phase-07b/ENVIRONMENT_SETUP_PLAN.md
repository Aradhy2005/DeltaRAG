# No-Docker environment setup plan

## A — Native Windows

Keep this as the preferred development environment if a trusted CPython 3.12 x64 installation and its locked Windows dependencies can load under existing policy. It uses the current workspace directly, avoids Windows-to-Linux filesystem overhead and tests Windows-specific behavior. The present uv-managed interpreter runs static checks but Windows Application Control denies two standard-library extensions as well as MyPy's native dependency. A different virtual environment pointing to the same blocked interpreter has no demonstrated benefit. [Windows diagnostics](ENVIRONMENT_DIAGNOSTICS.md)

With approval, use an already installed, organization-approved CPython 3.12 if one becomes available, or request an approved distribution and a fresh isolated environment. Have the machine administrator review the three Code Integrity events and verify approved publishers and artifacts under the existing security policy. Start with one import each for `unicodedata`, `_socket` and the locked `librt.internal`, then FastAPI and pytest. If the locked artifacts remain incompatible, escalate the runtime decision to the project lead and machine administrator. Keep any proposed lock change separately reviewable.

## B — WSL2 with isolated Python

The sandboxed `wsl.exe --list --verbose` initially returned `Wsl/E_ACCESSDENIED`. An approved read-only repeat succeeded and listed only `docker-desktop`, stopped, WSL version 2. That service distribution was not used. No general-purpose Linux distribution or existing Linux Python environment was available to verify. No WSL feature, distro or interpreter was installed or started.

If no compliant native environment can be identified, prefer an approved general-purpose WSL2 distribution or an existing trusted native Linux host. For WSL, use an isolated Python 3.12 virtual environment on the Linux filesystem from a reviewed source snapshot. This reduces known cross-filesystem overhead in Git and import-heavy tests. Windows-versus-WSL performance has not been measured. Use the same `uv.lock` and approved registries. Record OS, architecture, Python/uv/Git versions and model revision. The historical Linux run is a compatibility signal for Linux dependencies, not evidence of a working WSL environment. [Historical Phase 08 verification](../../../research/experiments/phase08-temporal-verification-demonstration.md)

## Approved reproduction sequence

1. Review the source candidate and worktree fingerprint, then work from its matching copy. Confirm a trusted Python 3.12 path with the import gates above.
2. Use the existing lock. After approval for isolation and dependency installation, run `uv sync --locked --python <approved-3.12>` from `backend/`. Only add `--extra embeddings` after approving the optional locked CPU wheels. Record the command and versions.
3. Run the static checks, collection and default suite with disposable fixture storage. Use the non-networked API tests before an approved loopback smoke. Measure coverage only if an approved existing tool is available.
4. For MiniLM use the pinned cached model if it passes provenance/file checks, with `DELTARAG_TEST_REAL_MODEL=1` on the two opt-in tests. Any new download requires approval. Record actual vector size and test results. Run genuine Ollama only after separately approving a prepared trusted local provider and model. The default test suite and lexical API need neither Ollama nor model weights.
5. Publish exact outcomes and source identity before using the baseline in research. [Regression plan and results](REGRESSION_VERIFICATION.md) · [Git baseline plan](GIT_BASELINE_PLAN.md)

Native Windows is the first choice once a compliant runtime passes the gates. The current setup supports static work only. WSL2 is the fallback when an approved general-purpose distro and trusted runtime can be supplied. No qualifying Linux runtime is available today.
