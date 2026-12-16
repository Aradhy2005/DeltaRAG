# Phase 06 retrieval implementation and demonstration

This engineering run uses the original, unchanged Phase 02 and Phase 05 synthetic repositories. Sections of the [research specification](../../docs/research/RESEARCH_SPECIFICATION.md) on change queries and hybrid retrieval provided context. The current engine takes a supplied query, retrieves candidates and preserves their evidence. Verification and experimental accuracy are outside this demonstration.

## Implementation reviewed and extended

Reviewed the contributor instructions, project status, architecture, algorithm and development guides, research protocol and proposal. Traced the existing repository allowlist and snapshot API, Git diff and AST evidence, Markdown ingestion, and B0 matching/rules before adding the retrieval entry point. Retrieval reuses the authorized internal ingestion service, and the baseline retains its own pinned comparison, matching and candidate IDs.

| File | Purpose |
| --- | --- |
| `backend/app/retrieval/tokenizer.py` | Unicode and technical token extraction for BM25. |
| `backend/app/retrieval/bm25.py` | In-memory postings and BM25 Okapi score calculation. |
| `backend/app/retrieval/semantic_search.py` | Actual-token subdivision, batches, vector validation, cosine and parent aggregation. |
| `backend/app/retrieval/fusion.py` | Independent one-based RRF with parent-ID deduplication. |
| `backend/app/retrieval/retrieval_service.py` | Pinned corpus construction, mode selection, ranking, fingerprint, status and timings. |
| `backend/app/providers/embeddings.py` | Provider/model protocol and safe public embedding error types. |
| `backend/app/providers/sentence_transformers.py` | Pinned CPU model preparation, optional lazy load, tokenizer, encoding and inference gating. |
| `backend/app/schemas/retrieval.py` | Validated request, effective configuration, hits, model metadata, summary and preview. |
| `backend/app/api/retrieval.py` | Applies the byte cap to the complete ordered result with a separate preview flag. |
| `backend/app/{retrieval,providers}/__init__.py` | Package declarations. |
| `backend/tests/unit/test_retrieval_algorithms.py` | Offline algorithm and provider-contract tests. |
| `backend/tests/integration/test_retrieval.py` | API and repository provenance tests, offline provider contract cases, opt-in real model check. |

The edited entry points are `backend/app/main.py`, `backend/app/api/repositories.py` and `backend/app/core/config.py`. The provider is instantiated only when the local repository router is enabled. The embedded model is loaded only on a semantic or hybrid request. Dependency and tooling changes are in `backend/pyproject.toml` and `backend/uv.lock`. User and method documentation was updated in the root README, `docs/architecture.md`, `docs/algorithms.md`, `docs/development-guide.md`, `docs/project-status.md` and the experimental protocol.

## Dependencies, methods and limits

The `embeddings` extra locks Sentence Transformers **5.2.3**, Transformers **4.57.6**, Hugging Face Hub **0.36.2**, and PyTorch **2.10.0+cpu** for Windows and Linux. The alternative PyPI PyTorch record for other platforms is **2.10.0**. Tokenizers **0.22.2**, safetensors **0.8.0**, NumPy **2.5.5**, SciPy **1.18.1**, and scikit-learn **1.9.1** are among the locked optional transitives. The [lockfile](../../backend/uv.lock) records all 65 resolved entries with platform markers and hashes. Git inspection, Markdown ingestion, lexical retrieval and B0 require no optional embedding packages.

The selected model is `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, with a 384-dimensional vector and a 256-token input limit. Preparation downloads ten allowlisted files including the safetensors weights. Inference opens the prepared files locally, disables remote custom code, validates actual metadata, and applies no fallback. The symmetric model encodes queries and documents with the same encoder. The provider validates the actual tokenizer length including special tokens; oversize documentation inputs are subdivided while preserving the exact original evidence. [Model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [Sentence Transformers 5.2.3](https://pypi.org/project/sentence-transformers/5.2.3/)

Lexical search uses distinct query tokens, positive smoothed IDF and normalized document length with `k1=1.5` and `b=0.75`. Semantic search scores normalized vectors with cosine and uses maximum subdivision similarity as the parent score. Hybrid computes `sum(1/(60+rank))` over available one-based BM25 and cosine ranks. Lower-level rank ties use path, source offset and chunk ID. [Implementation details and small examples](../../docs/algorithms.md#implemented-version-aware-retrieval) · [RRF paper](https://doi.org/10.1145/1571941.1572114)

The repository index is rebuilt per request. Corpus identity records the actual pinned inputs and their representation. Model instances are reused per process. Defaults are section-aware 1,200/2,000/150-character chunking, 256 parent chunks, 512,000 embedded characters, 1,024 subdivisions, batch size 16, lexical and cosine depth 100 each, one admitted embedding session and a 256 KiB JSON preview. In larger corpora the semantic budget can omit a deterministic prefix remainder and mark indexing incomplete. Maximum subdivision scoring can favor long chunks. Separate analysis and HTTP completeness indicators prevent interpreting a shortened preview as a search failure. The synchronous endpoint uses the existing FastAPI worker dispatch. The API does not accept model-cache paths or download URLs. Repository Markdown and query text are treated as input data for local computation.

## Request and Windows verification

Predeclared query for both fixtures and all modes:

> Authentication token expiration duration changed from 60 to 15 minutes

Use `POST /api/v1/repositories/scenarios/retrieval/search` with this JSON:

~~~json
{
  "revision": "1e1f1cefb40fba148841fe52a74726310f3d32b1",
  "query": "Authentication token expiration duration changed from 60 to 15 minutes",
  "mode": "LEXICAL",
  "top_k": 5
}
~~~

For the Phase 02 fixture use `/repositories/demo/retrieval/search` with head `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5`. The semantic-only target reads “Authentication tokens remain valid for one hour.” In the A–G fixture it competes with explicit, corrected, internal and unrelated examples, including an unrelated numeric distractor.

The Windows loopback API returned these lexical rankings. Score display is rounded to six decimal places. Corpus IDs below are from that run.

| Fixture | Rank | Document | BM25 |
| --- | ---: | --- | ---: |
| Phase 02 | 1 | `docs/authentication.md` | 0.990210 |
| Phase 05 | 1 | `docs/c-updated.md` | 4.682791 |
| Phase 05 | 2 | `docs/a-explicit-stale.md` | 4.049374 |
| Phase 05 | 3 | `docs/b-semantic-only.md` | 1.667617 |
| Phase 05 | 4 | `docs/g-unrelated-number.md` | 1.158732 |
| Phase 05 | 5 | `docs/e-removed.md` | 0.558330 |

| Fixture | Corpus fingerprint | Indexed chunks | Indexing ms | Search ms |
| --- | --- | ---: | ---: | ---: |
| Phase 02 | `ad0e645f8bf4bb0b733c23ec1b6eee8af9fb3ba452db22ea7f31f599c739a35d` | 2 | 1180.900 | 0.257 |
| Phase 05 | `383ddc10c910eade438ae1c2c301b9197eef7358c61362a30ad4c682d0e89f1d` | 7 | 1955.570 | 0.996 |

The Windows lexical results were complete. BM25 matched shared words such as authentication and token in the semantic-only target, even though it supplied no admissible reference for B0. The Windows verification prepared the selected model, then Windows Application Control blocked the `regex` native extension imported by Transformers. Both dense modes returned **503 `embedding_unavailable`** with no ranked output on Windows.

This projection of the Phase 02 response shows the lexical rank and cited text. The full response also contains IDs, offsets, fingerprints, configuration, stage flags and durations.

```json
{
  "repository_id": "demo",
  "commit_sha": "3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5",
  "mode": "LEXICAL",
  "model": null,
  "hits": [
    {
      "rank": 1,
      "path": "docs/authentication.md",
      "start_line": 1,
      "end_line": 1,
      "source_content": "Authentication tokens remain valid for one hour.\n",
      "lexical_score": 0.9902102579427791,
      "lexical_rank": 1
    }
  ],
  "preview_complete": true
}
```

### B0 and earlier API regressions

- Phase 02 returned six `NO_MATCH` records, zero candidates and zero findings, with complete processing.
- Phase 05 returned three matched changes across four candidate documents, and the same two findings on `docs/a-explicit-stale.md` and `docs/e-removed.md`. Rules disabled produced the same ordered candidate IDs. Both fixture working-tree states remained unchanged.
- System health, info, OpenAPI, Swagger UI, authorized repository discovery/metadata, history, file list/read, comparison, ingestion and structural analysis returned 200 on loopback. The fixtures supplied the same full revision IDs as their prior recorded demonstrations.

See the [PowerShell runbook](../../docs/development-guide.md#version-aware-retrieval) for setup, both fixture requests and the full test suite.
## Linux CPU model run

The separately verified CPU run used local Linux CPython 3.12.16 and Git 2.39.5 in an isolated verification container. The checkout and model cache were mounted read-only. Hugging Face and Transformers were set to offline mode during execution. Repository content stayed on the workstation. Docker served solely as a verification environment.

The actual provider reported MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, Sentence Transformers 5.2.3, Transformers 4.57.6, PyTorch 2.10.0+cpu, 384 dimensions, 256 tokens and CPU execution. The prepared safetensors file SHA-256 was `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`. The separate real-model test passed. It exercised the actual tokenizer on an oversized document, rejected a 300-word query, verified scorer bounds and checked warm reuse in hybrid mode.

These are the returned rankings with one shared predeclared query, the defaults above, and no query tuning. Parenthetical numbers are ranks in the contributing list. The displayed rank for hybrid is its fused rank. Scores are rounded for readability.

| Fixture | Mode | Rank | Document | BM25 (rank) | Cosine (rank) | RRF |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| Phase 02 | LEXICAL | 1 | `docs/authentication.md` | 0.990210 (1) | — | — |
| Phase 02 | SEMANTIC | 1 | `docs/authentication.md` | — | 0.612968 (1) | — |
| Phase 02 | SEMANTIC | 2 | `docs/release notes.md` | — | -0.122433 (2) | — |
| Phase 02 | HYBRID | 1 | `docs/authentication.md` | 0.990210 (1) | 0.612968 (1) | 0.03278689 |
| Phase 02 | HYBRID | 2 | `docs/release notes.md` | — | -0.122433 (2) | 0.01612903 |
| Phase 05 | LEXICAL | 1 | `docs/c-updated.md` | 4.682791 (1) | — | — |
| Phase 05 | LEXICAL | 2 | `docs/a-explicit-stale.md` | 4.049374 (2) | — | — |
| Phase 05 | LEXICAL | 3 | `docs/b-semantic-only.md` | 1.667617 (3) | — | — |
| Phase 05 | LEXICAL | 4 | `docs/g-unrelated-number.md` | 1.158732 (4) | — | — |
| Phase 05 | LEXICAL | 5 | `docs/e-removed.md` | 0.558330 (5) | — | — |
| Phase 05 | SEMANTIC | 1 | `docs/c-updated.md` | — | 0.624603 (1) | — |
| Phase 05 | SEMANTIC | 2 | `docs/a-explicit-stale.md` | — | 0.579234 (2) | — |
| Phase 05 | SEMANTIC | 3 | `docs/b-semantic-only.md` | — | 0.503850 (3) | — |
| Phase 05 | SEMANTIC | 4 | `docs/f-internal.md` | — | 0.154000 (4) | — |
| Phase 05 | SEMANTIC | 5 | `docs/e-removed.md` | — | 0.123571 (5) | — |
| Phase 05 | HYBRID | 1 | `docs/c-updated.md` | 4.682791 (1) | 0.624603 (1) | 0.03278689 |
| Phase 05 | HYBRID | 2 | `docs/a-explicit-stale.md` | 4.049374 (2) | 0.579234 (2) | 0.03225806 |
| Phase 05 | HYBRID | 3 | `docs/b-semantic-only.md` | 1.667617 (3) | 0.503850 (3) | 0.03174603 |
| Phase 05 | HYBRID | 4 | `docs/f-internal.md` | 0.544232 (6) | 0.154000 (4) | 0.03077652 |
| Phase 05 | HYBRID | 5 | `docs/g-unrelated-number.md` | 1.158732 (4) | 0.084392 (6) | 0.03077652 |

The paraphrased authentication document was first in all three modes on the Phase 02 fixture and third in all three on the A–G fixture. The changed-in-place documentation ranked first in the A–G fixture. The unrelated numeric distractor was fourth for BM25 and fifth after fusion. Its presence illustrates why ranked relevance does not establish a contradiction.

| Fixture | Mode | Chunks | Embedded spans | Indexing ms | Search ms | Model init ms | State |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Phase 02 | LEXICAL | 2 | 0 | 1860.217 | 0.190 | — | — |
| Phase 02 | SEMANTIC | 2 | 2 | 2386.499 | 28.863 | 21993.937 | Cold |
| Phase 02 | HYBRID | 2 | 2 | 1873.467 | 18.565 | 0.000 | Warm |
| Phase 05 | LEXICAL | 7 | 0 | 3158.177 | 0.323 | — | — |
| Phase 05 | SEMANTIC | 7 | 7 | 3752.892 | 27.432 | 0.000 | Warm |
| Phase 05 | HYBRID | 7 | 7 | 3328.049 | 22.275 | 0.000 | Warm |

| Fixture | Mode | Corpus fingerprint |
| --- | --- | --- |
| Phase 02 | LEXICAL | `ad0e645f8bf4bb0b733c23ec1b6eee8af9fb3ba452db22ea7f31f599c739a35d` |
| Phase 02 | SEMANTIC | `410fd1c7a20f04e23613034dc5e699001e7e942762c303946709988a69e1a2a9` |
| Phase 02 | HYBRID | `410fd1c7a20f04e23613034dc5e699001e7e942762c303946709988a69e1a2a9` |
| Phase 05 | LEXICAL | `383ddc10c910eade438ae1c2c301b9197eef7358c61362a30ad4c682d0e89f1d` |
| Phase 05 | SEMANTIC | `1e7c6989afd4c5fb9fd3036c91b85def025ce0419642991eb615971ad9738d6d` |
| Phase 05 | HYBRID | `1e7c6989afd4c5fb9fd3036c91b85def025ce0419642991eb615971ad9738d6d` |

All six Linux requests completed ingestion and indexing. Repeating the run reproduced their ranks and scores exactly on this host. Indexing time includes Git access and building the request's index. Cold initialization includes the local model/library load. Warm inference reused the loaded model and recomputed the embeddings for that request. These are individual elapsed observations on one verification host. CPU library and host variation can affect scores at floating-point precision and affect timing.
## Quality checks and readiness

| Check | Result |
| --- | --- |
| Offline uv lock validation | Passed, 65 package records |
| Ruff format and lint from `backend/` | Passed, 68 Python files formatted |
| Strict MyPy with the locked pure-Python wheel | Passed, 68 Python files |
| Complete default Pytest suite on Windows | 142 passed, one opt-in real-model test skipped, in 228.44 seconds |
| Offline retrieval tests with embedding packages absent | 17 passed in a separate base-only Windows environment |
| Opt-in real-model test on Linux | One passed, with the 142 other cases deselected |
| Loopback API and B0 regressions | Passed for the recorded endpoints and both pinned fixture pairs |
| `git diff --check`, Markdown file links and credential-marker review | Passed on the scoped text files |

Windows and Linux used the same working-tree dependency spec and lock. Model weights and verification package environments are ignored. Native Windows semantic inference remains blocked on this workstation. Genuine CPU semantic and hybrid retrieval and the model-dependent test succeeded locally on Linux.

The retrieval interface is ready for the next phase's use with an explicit query and pinned revision. Future stages still need change-query generation and temporal or LLM verification. The synthetic rankings establish functional behavior on these fixtures and carry no benchmark quality claim.
