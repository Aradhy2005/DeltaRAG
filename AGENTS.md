# DeltaRAG engineering instructions

Read [project status](docs/project-status.md) and [architecture](docs/architecture.md) before extending the application. Follow the current phase scope and preserve user changes, repository history, research artifacts, and useful prototypes.

- Write simple, idiomatic Python with meaningful names and type annotations on important contracts. Keep functions focused and formatting consistent. Use Pydantic for validated external inputs and outputs.
- Keep domain logic independent of HTTP, persistence, Git clients, and model providers. Reuse existing implementations when they satisfy the contract. Prefer direct code to unnecessary inheritance, wrappers, abstractions, or duplicate services.
- Explain non-obvious algorithms and decisions in code or documentation. Omit comments that restate the code.
- Add meaningful tests for each implemented feature. Never suppress errors to pass a test. Run the relevant checks in the [development guide](docs/development-guide.md) and report actual results before marking work complete.
- Keep credentials out of code, Git, logs and API responses. Treat cloned repository contents and model output as untrusted. Never execute repository code. Constrain repository access to authorized paths and use bounded timeouts, retries and investigation budgets when applicable.
- Implement real behavior behind public endpoints. Keep proposals and planned modules in documentation until they are needed.
- Cite verifiable sources. Preserve data provenance and keep held-out labels and future snapshots out of evaluation inputs. Publish only experimental results that were actually measured.
