# DeltaRAG engineering instructions

Read [project status](docs/project-status.md) and [architecture](docs/architecture.md) before extending the application. Follow the current phase scope and preserve user changes, repository history, research artifacts, and useful prototypes.

- Write simple, idiomatic Python with meaningful names and type annotations on important contracts. Keep functions focused and formatting consistent. Use Pydantic for validated external inputs and outputs.
- Keep domain logic independent of HTTP, persistence, Git clients, and model providers. Reuse existing implementations when they satisfy the contract. Prefer direct code to unnecessary inheritance, wrappers, abstractions, or duplicate services.
- Explain non-obvious algorithms and decisions in code or documentation. Omit comments that restate the code.
- Add meaningful tests for each implemented feature. Never suppress errors to pass a test. Run the relevant checks in the [development guide](docs/development-guide.md) and report actual results before marking work complete.
- Keep credentials out of code, Git, logs and API responses. Treat cloned repository contents and model output as untrusted. Never execute repository code. Constrain repository access to authorized paths and use bounded timeouts, retries and investigation budgets when applicable.
- Implement real behavior behind public endpoints. Keep proposals and planned modules in documentation until they are needed.
- Cite verifiable sources. Preserve data provenance and keep held-out labels and future snapshots out of evaluation inputs. Publish only experimental results that were actually measured.

## Git and release policy

Follow this workflow after every implemented and verified feature or development milestone. The permanent no-Docker constraint applies to development, verification and release work.

1. Run the applicable tests, formatting, lint and regression checks. Record measured engineering results and known limitations, including checks that could not run.
2. Inspect changed, untracked and ignored files. Review repository hygiene and update `.gitignore` where justified. Preserve required source, tests, dependency locks and reproducibility documentation. Exclude credentials, private research material, personal information, local paths, machine-specific configuration, generated artifacts, environments, model weights and unnecessary binaries.
3. Scan proposed commit contents without exposing secret values. Stage only explicitly reviewed paths. Inspect the full staged diff and remove unrelated changes from the proposed commit while preserving them in the working tree.
4. Prepare a descriptive [Conventional Commit](https://www.conventionalcommits.org/). Request approval identifying the commit and the intended GitHub remote and branch. Commit and push only the actions expressly approved.
5. Before pushing, inspect every unpublished commit that would be sent to the remote, including intermediate changes. Keep unverified features, sensitive information and unnecessary local files out of the push. After pushing, verify the remote branch SHA matches the intended local commit.
6. Create milestone version tags only after approval. Force pushes and rewrites of published history require explicit approval.

## Quantitative metrics tracking

After every verified feature or milestone, update the [engineering ledger](docs/metrics/ENGINEERING_METRICS.json), [measurement history](docs/metrics/METRICS_HISTORY.csv), [research metrics](docs/metrics/RESEARCH_METRICS.csv) where applicable, and [resume evidence](docs/metrics/RESUME_EVIDENCE.md). Record the run date, tested SHA or source fingerprint, metric value and unit, method and command, environment, fixture or dataset size, limitations, and repository-relative evidence. Preserve prior entries and append any corrections with a reference to the affected ID.

Separate engineering checks, synthetic fixtures and independent research outcomes. Label entries as measured, historical, proposed, blocked or unavailable. Leave unmeasured values empty and explain missing provenance. Compare absolute and relative changes only when scope, inputs, environment and measurement methods are comparable. Before staging or publishing, check the trackers for secrets, personal information and machine-specific paths. Use verified measurements for resume claims.
