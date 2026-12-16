# ADR 0001 · Python backend

**Status** — Accepted for Phase 01.

DeltaRAG needs a backend that can support Git analysis, lightweight research scripts, information retrieval, and a versioned HTTP API. Python 3.12 supports these workflows with one toolchain and gives the project access to Python AST, mature Git and parsing libraries, and the broader evaluation ecosystem. FastAPI integrates Pydantic validation and OpenAPI generation while allowing HTTP handlers to stay separate from analysis logic. Uvicorn runs the ASGI app.

Use uv and its lockfile for reproducible dependency resolution. Keep platform support and dependencies verified by running tests on the target Python version. Use PostgreSQL with pgvector for the planned persistent metadata and vector storage. Retain the historical ChromaDB prototype as a reference in Git history. Add SQLAlchemy, Alembic, Git, parsing, retrieval and AI dependencies when corresponding features need them. The planned frontend can consume the API through its versioned schema.
