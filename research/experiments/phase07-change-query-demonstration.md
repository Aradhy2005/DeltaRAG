# Phase 07 structured change-aware retrieval demonstration

This run uses the existing Phase 02 and Phase 05 synthetic repositories. The runner checks both fixture worktrees and refs before and after. Q0–Q3 receive the same pinned revision pairs and generate their queries from code changes. The rankings describe these fixtures. Formal comparison requires independent benchmark labels.

## Review and implementation

Reviewed the repository instructions, project status, algorithms, architecture, experimental protocol, recorded Phase 06 execution and relevant pages of the [research specification](../../docs/research/RESEARCH_SPECIFICATION.md). The source review traced the authorized Git comparison into AST evidence and Markdown into BM25, MiniLM and RRF. The B0 workflow and the manual retrieval route remain independently usable.

| File | Role |
| --- | --- |
| `backend/app/retrieval/change_query_builder.py` | Generates bounded raw or structured queries and records IDs, source fields, omissions and token use. |
| `backend/app/analysis/deltarag_service.py` | Pins both revisions, shares a diff and corpus, executes queries and links change, query and chunk IDs. |
| `backend/app/schemas/deltarag.py` | Defines the request, limits, query provenance, associations, statuses and HTTP preview. |
| `backend/app/api/deltarag.py` | Selects complete change groups and their referenced evidence within the HTTP byte budget. |
| `scripts/run_change_query_demo.py` | Executes both pinned fixtures, checks API/B0 behavior and fixture state, and emits reproducible JSON. |
| `backend/tests/unit/test_change_query_builder.py` | Verifies deterministic IDs, technical names, all supported templates, raw evidence, omissions and budgets. |
| `backend/tests/integration/test_deltarag_analysis.py` | Verifies corpus/model reuse, many-to-many associations, isolation, limits, authorization, error handling and genuine MiniLM integration. |

The existing router registers the new service. The AST service accepts an already-produced internal comparison. The retrieval service provides a request-local `PreparedCorpus` using the same Phase 06 scoring and corpus fingerprint. Common ranking fields are in the existing retrieval schema. README, architecture, algorithms, development guide, project status and experimental protocol describe the stage. Phase 07 uses the existing dependency lock.

## Method and controls

Raw queries use actual deleted, added and context lines from matching hunks and both paths where applicable. Structured queries use the qualified symbol, category template, observed properties, mechanical splitting of identifiers, path and historical excerpts. Structural fingerprints remain in evidence metadata. Unclassified changes and unavailable raw hunks get explicit outcomes. Each association is unique per structured change and version-specific parent chunk. Documentation, old/new code and each contributing query remain reachable by their identifiers. One head corpus serves the request, and dense document vectors are computed once before query scoring.

Builder **1.0.0** admits whole fields within 768 characters, examines up to 64 raw fields, and in dense modes applies the actual model tokenizer and a 256-token ceiling including special tokens. The response records query IDs, exact text, actual token counts when applicable, source fields, and omission diagnostics. One combined query is produced per eligible record.

| Configuration | Query representation | Retrieval |
| --- | --- | --- |
| Q0 | `UNSTRUCTURED_DELTA` | BM25 |
| Q1 | `UNSTRUCTURED_DELTA` | MiniLM cosine |
| Q2 | `UNSTRUCTURED_DELTA` | BM25 + MiniLM via RRF |
| Q3 | `STRUCTURED_DELTA` | BM25 + MiniLM via RRF |

The demonstration uses five candidates per change, depth 100 per contributing ranking, BM25 `k1=1.5` and `b=0.75`, RRF `k=60`, and a 1 MiB preview ceiling. Default chunking and indexing limits apply. Q2/Q3 share both retrieval settings and the pinned corpus; Q0 applies the common character budget without a model tokenizer. [Algorithm and category wording](../../docs/algorithms.md#implemented-structured-change-aware-retrieval) · [Experimental protocol](../methodology/experimental-protocol.md)

| Fixture | Base | Head |
| --- | --- | --- |
| Phase 02 | `8eb4f1337e28f2a8cf4c1008590ad5e054c594d0` | `3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5` |
| Phase 05 | `5709cfea477aab322b288e9338ad6a54f801a4b1` | `1e1f1cefb40fba148841fe52a74726310f3d32b1` |

## Request format

~~~http
POST /api/v1/repositories/scenarios/analysis/deltarag
Content-Type: application/json
~~~

~~~json
{
  "base_revision": "5709cfea477aab322b288e9338ad6a54f801a4b1",
  "head_revision": "1e1f1cefb40fba148841fe52a74726310f3d32b1",
  "query_strategy": "STRUCTURED_DELTA",
  "retrieval_mode": "HYBRID",
  "top_k": 5
}
~~~

The response links candidate `change_id` to `changes`, `query_ids` to `queries` and `chunk_id` to `documents`. It also includes per-file issues, unmatched or limited outcomes, timings and independent processing and preview flags. [Exact PowerShell and Linux commands](../../docs/development-guide.md#structured-change-aware-retrieval)

## Functional verification

| Check | Result |
| --- | --- |
| Offline uv lock validation | Passed, 65 lock entries |
| Ruff format and lint | Passed, 75 Python files formatted |
| Strict MyPy | Passed across 75 Python files using the locked pure-Python wheel on Windows |
| Complete base-only default suite on Linux | 174 passed, 2 real-model tests skipped, in 80.43 s |
| Focused Phase 07 tests on managed Windows CPython 3.12.13 | 32 passed, 1 real-model test skipped |
| Opt-in real-model suite on Linux | 2 passed, 174 deselected, in 48.14 s |
| Windows live API | Phase 07 structured lexical returned 200 for the Phase 05 fixture. Its three changes produced seven associations. OpenAPI listed the route. A dense request in the base-only environment returned `503 embedding_unavailable`. |

The Linux runs reused the locally inspected Phase 06 Python 3.12 Bookworm image at digest `sha256:d1f53c761efb83cc3c238a8ee02e85384c7482f2b282fcbc817e5a38e3d55cd7` with a read-only checkout mount. The dense run used the existing local model artifacts and offline inference settings. Earlier native Windows dense execution was limited by Windows Application Control. In this phase dense inference was verified on Linux and Windows verification used the base-only environment.

The Windows fixture runner also checked the existing endpoints and B0 on both pinned pairs. Q0 returned one and seven total associations for Phase 02 and 05 respectively. Structured lexical returned zero and seven. Those differences are measured with the original fixtures and unchanged query construction rules. The source and candidate links are available for later verification work. Query omissions, same-file hunk context, technical vocabulary mismatches and the fixed result budget can all affect the returned ranks.

## Measured Linux Q0–Q3 rankings

The dense run used CPU MiniLM with the pinned model metadata below. The observed rankings use the same head and source changes throughout each fixture. Scores in tables are rounded for display.

~~~json
{
  "model_id": "sentence-transformers/all-MiniLM-L6-v2",
  "revision": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
  "library_version": "5.2.3",
  "transformers_version": "4.57.6",
  "torch_version": "2.10.0+cpu",
  "dimensions": 384,
  "max_input_tokens": 256,
  "device": "cpu",
  "max_concurrent_inferences": 1,
  "max_concurrent_sessions": 1
}
~~~

### Authentication target

Ranks refer to the query generated for the change to TOKEN_EXPIRY_MINUTES. A dash means the target was absent from that configuration's returned list.

| Fixture | Q0 rank | Q1 rank | Q2 rank | Q3 rank |
| --- | ---: | ---: | ---: | ---: |
| Phase 02 | — | 1 | 1 | 1 |
| Phase 05 | — | 3 | 4 | — |

### Timing, corpus and completeness

Index time is separate from pinned Markdown ingestion. Cold initialization measures model load. Warm requests rebuild the request-local corpus using the loaded model. Completeness is the processing flag, and every demo response fit its HTTP preview.

| Fixture | Mode | Queries | Links | Ingest ms | Index ms | Query generation ms | Retrieval ms | Model init ms | Model state | Complete |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Phase 02 | Q0 | 6 | 1 | 771.464 | 1.146 | 1.724 | 10.474 | — | — | true |
| Phase 02 | Q1 | 6 | 12 | 932.911 | 1037.398 | 20.904 | 635.644 | 60062.685 | Cold | true |
| Phase 02 | Q2 | 6 | 12 | 924.542 | 95.947 | 30.404 | 524.594 | 0.0 | Warm | true |
| Phase 02 | Q3 | 6 | 12 | 666.555 | 35.57 | 12.231 | 176.038 | 0.0 | Warm | true |
| Phase 05 | Q0 | 3 | 7 | 1629.542 | 1.114 | 0.549 | 2.546 | — | — | true |
| Phase 05 | Q1 | 3 | 15 | 1461.193 | 101.125 | 5.207 | 73.188 | 0.0 | Warm | true |
| Phase 05 | Q2 | 3 | 15 | 1260.632 | 98.145 | 4.703 | 73.301 | 0.0 | Warm | true |
| Phase 05 | Q3 | 3 | 15 | 1512.087 | 67.899 | 5.009 | 65.703 | 0.0 | Warm | true |

| Fixture | Mode | Corpus ID |
| --- | --- | --- |
| Phase 02 | Q0 | `ad0e645f8bf4bb0b733c23ec1b6eee8af9fb3ba452db22ea7f31f599c739a35d` |
| Phase 02 | Q1–Q3 | `410fd1c7a20f04e23613034dc5e699001e7e942762c303946709988a69e1a2a9` |
| Phase 05 | Q0 | `383ddc10c910eade438ae1c2c301b9197eef7358c61362a30ad4c682d0e89f1d` |
| Phase 05 | Q1–Q3 | `1e7c6989afd4c5fb9fd3036c91b85def025ce0419642991eb615971ad9738d6d` |

### Exact generated queries and ranked associations

When multiple modes generated identical text and field selections, they share one displayed query block. A rank appears only for a returned candidate. Parenthetical ranks are the contributing lexical or semantic ranks.

#### Phase 02 source changes

##### `TOKEN_EXPIRY_MINUTES` — CONSTANT_VALUE_CHANGED

Change ID `5ddf0bba70255ca60a20223098cb75fa92ca24792c8e7df8b61001a2d0c1dd21`. Base `config/auth.py:1–1`. Head `config/auth.py:1–1`.

Old source

~~~python
TOKEN_EXPIRY_MINUTES = 60
~~~

New source

~~~python
TOKEN_EXPIRY_MINUTES = 15
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `7bc6b04f003d932267ed7715a10a09311a49be8978d0169147c260a1b7111420` | — |
| Q1 | `0e6d6bf2939b455824fe5cedec83ac6102e9b86aedf683e26803b7503e2fc37e` | 31/256 |
| Q2 | `0e6d6bf2939b455824fe5cedec83ac6102e9b86aedf683e26803b7503e2fc37e` | 31/256 |
| Q3 | `30dd5c859a2a99c458037331c2e6ccd82480bb16a4f064972dd69fa60bfc3e30` | 52/256 |

**Q0, Q1, Q2 query**

~~~text
-TOKEN_EXPIRY_MINUTES = 60
+TOKEN_EXPIRY_MINUTES = 15
config/auth.py
~~~

Fields used include `hunk_1_removed_1`, `hunk_1_added_2`, `path`.

**Q3 query**

~~~text
TOKEN_EXPIRY_MINUTES
Constant assignment changed.
from 60 to 15.
token expiry minutes
config/auth.py
assignment
value
TOKEN_EXPIRY_MINUTES = 60
TOKEN_EXPIRY_MINUTES = 15
~~~

Fields used include `qualified_name`, `category`, `literal_transition`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | — | NO_CANDIDATES | — | — | — |
| Q1 | 1 | `docs/authentication.md:1–1` | — | 0.576044 (1) | — |
| Q1 | 2 | `docs/release notes.md:1–3` | — | -0.017853 (2) | — |
| Q2 | 1 | `docs/authentication.md:1–1` | — | 0.576044 (1) | 0.016393 (1) |
| Q2 | 2 | `docs/release notes.md:1–3` | — | -0.017853 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/authentication.md:1–1` | — | 0.547088 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/release notes.md:1–3` | — | -0.071603 (2) | 0.016129 (2) |

##### `INTERNAL_BUFFER` — CONSTANT_VALUE_CHANGED

Change ID `3852395e04ea8bc0c5511df775b9cee507bf36332cc74b91018a7695004be269`. Base `src/internal.py:1–1`. Head `src/internal.py:1–1`.

Old source

~~~python
INTERNAL_BUFFER = 16
~~~

New source

~~~python
INTERNAL_BUFFER = 32
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `bb86f065a358c08a01e77f4e1ce7789eb0b57d96c60c08ccd56c86a3a025d40d` | — |
| Q1 | `52937b4b79bb63101467e31f5280750a24ebd5c76d29e1a55cd0c5aa10101672` | 21/256 |
| Q2 | `52937b4b79bb63101467e31f5280750a24ebd5c76d29e1a55cd0c5aa10101672` | 21/256 |
| Q3 | `6eb6c94e42e1f961e8380d06457f491b6f0fa21fcfdefd6f4bb51380c6b2afc7` | 35/256 |

**Q0, Q1, Q2 query**

~~~text
-INTERNAL_BUFFER = 16
+INTERNAL_BUFFER = 32
src/internal.py
~~~

Fields used include `hunk_1_removed_1`, `hunk_1_added_2`, `path`.

**Q3 query**

~~~text
INTERNAL_BUFFER
Constant assignment changed.
from 16 to 32.
internal buffer
src/internal.py
assignment
value
INTERNAL_BUFFER = 16
INTERNAL_BUFFER = 32
~~~

Fields used include `qualified_name`, `category`, `literal_transition`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | — | NO_CANDIDATES | — | — | — |
| Q1 | 1 | `docs/release notes.md:1–3` | — | 0.116538 (1) | — |
| Q1 | 2 | `docs/authentication.md:1–1` | — | 0.024783 (2) | — |
| Q2 | 1 | `docs/release notes.md:1–3` | — | 0.116538 (1) | 0.016393 (1) |
| Q2 | 2 | `docs/authentication.md:1–1` | — | 0.024783 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/authentication.md:1–1` | — | 0.058519 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/release notes.md:1–3` | — | 0.014204 (2) | 0.016129 (2) |

##### `legacy` — FUNCTION_REMOVED

Change ID `585795d2ee63f64ffe6ba45764f3688a37cdb49d7a2933f963740385a5e2727d`. Base `src/legacy.py:1–2`. Head —.

Old source

~~~python
def legacy():
    return False
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `6cfefecb710a391ea859d3cbe90c01dafe31ec67691de7aa9ed8cc15085fd61e` | — |
| Q1 | `1061b699e81b3db940224193c73465ae0c85ee6f5a15dd9e87e7a46637ea867c` | 18/256 |
| Q2 | `1061b699e81b3db940224193c73465ae0c85ee6f5a15dd9e87e7a46637ea867c` | 18/256 |
| Q3 | `6e8fa0c8a1f121d01275fb31f59039dbcbb162c0267795a3893d691f83dd2fd3` | 53/256 |

**Q0, Q1, Q2 query**

~~~text
-def legacy():
src/legacy.py
-    return False
~~~

Fields used include `hunk_1_removed_1`, `old_path`, `hunk_1_removed_2`.

**Q3 query**

~~~text
legacy
Function definition removed.
old property (structure): {"decorators": [], "kind": "FUNCTION", "parameters": []}
src/legacy.py
function
binding
def legacy():
    return False
~~~

Fields used include `qualified_name`, `category`, `old_property`, `old_path`, `symbol_type`, `property_name`, `old_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | — | NO_CANDIDATES | — | — | — |
| Q1 | 1 | `docs/release notes.md:1–3` | — | 0.090509 (1) | — |
| Q1 | 2 | `docs/authentication.md:1–1` | — | 0.042710 (2) | — |
| Q2 | 1 | `docs/release notes.md:1–3` | — | 0.090509 (1) | 0.016393 (1) |
| Q2 | 2 | `docs/authentication.md:1–1` | — | 0.042710 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/release notes.md:1–3` | — | 0.067193 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/authentication.md:1–1` | — | 0.018046 (2) | 0.016129 (2) |

##### `VALUE_02` — CONSTANT_VALUE_CHANGED

Change ID `1debf9d9f2597c9f86fcd7f7d963fbc9dbf56e4d8926dc73215c5f8e856fdf19`. Base `src/multiple.py:2–2`. Head `src/multiple.py:2–2`.

Old source

~~~python
VALUE_02 = 2
~~~

New source

~~~python
VALUE_02 = 20
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `5d8bff85ad6aae2bb16c059af1c00ea51aae9a99057fe7bcf37a559abc951196` | — |
| Q1 | `72915fecfbdf08616160adcf7a1f77820d0f31007b1fc08b4c1860f3e51e3717` | 41/256 |
| Q2 | `72915fecfbdf08616160adcf7a1f77820d0f31007b1fc08b4c1860f3e51e3717` | 41/256 |
| Q3 | `06dedcf39e19a871c980295b6ab9da015cac95d1f849731f2f740612889067ad` | 35/256 |

**Q0, Q1, Q2 query**

~~~text
-VALUE_02 = 2
+VALUE_02 = 20
src/multiple.py
 VALUE_01 = 1
 VALUE_03 = 3
 VALUE_04 = 4
 VALUE_05 = 5
~~~

Fields used include `hunk_1_removed_2`, `hunk_1_added_3`, `path`, `hunk_1_context_1`, `hunk_1_context_4`, `hunk_1_context_5`, `hunk_1_context_6`.

**Q3 query**

~~~text
VALUE_02
Constant assignment changed.
from 2 to 20.
value 02
src/multiple.py
assignment
value
VALUE_02 = 2
VALUE_02 = 20
~~~

Fields used include `qualified_name`, `category`, `literal_transition`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | — | NO_CANDIDATES | — | — | — |
| Q1 | 1 | `docs/release notes.md:1–3` | — | 0.059313 (1) | — |
| Q1 | 2 | `docs/authentication.md:1–1` | — | -0.008623 (2) | — |
| Q2 | 1 | `docs/release notes.md:1–3` | — | 0.059313 (1) | 0.016393 (1) |
| Q2 | 2 | `docs/authentication.md:1–1` | — | -0.008623 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/authentication.md:1–1` | — | 0.065786 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/release notes.md:1–3` | — | 0.034238 (2) | 0.016129 (2) |

##### `VALUE_24` — CONSTANT_VALUE_CHANGED

Change ID `ea166565e2ab46277c158dd3b966c91d2b33080e3e042b96c93ab6af4645a222`. Base `src/multiple.py:24–24`. Head `src/multiple.py:24–24`.

Old source

~~~python
VALUE_24 = 24
~~~

New source

~~~python
VALUE_24 = 240
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `ed5857e10989527ff1f65edc55bcf983ac71f95cbf999309c876c8f6052c33d0` | — |
| Q1 | `8dbf59cb3084878eeeae9a048bc3d051e187790a2677dc878df08dfbb9eebb17` | 41/256 |
| Q2 | `8dbf59cb3084878eeeae9a048bc3d051e187790a2677dc878df08dfbb9eebb17` | 41/256 |
| Q3 | `37777eab76a1c909ad667c7742c2de57c0ae15b7f2e7754fe34bdb210f0e3512` | 35/256 |

**Q0, Q1, Q2 query**

~~~text
-VALUE_24 = 24
+VALUE_24 = 240
src/multiple.py
 VALUE_21 = 21
 VALUE_22 = 22
 VALUE_23 = 23
 VALUE_25 = 25
~~~

Fields used include `hunk_2_removed_4`, `hunk_2_added_5`, `path`, `hunk_2_context_1`, `hunk_2_context_2`, `hunk_2_context_3`, `hunk_2_context_6`.

**Q3 query**

~~~text
VALUE_24
Constant assignment changed.
from 24 to 240.
value 24
src/multiple.py
assignment
value
VALUE_24 = 24
VALUE_24 = 240
~~~

Fields used include `qualified_name`, `category`, `literal_transition`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | — | NO_CANDIDATES | — | — | — |
| Q1 | 1 | `docs/release notes.md:1–3` | — | 0.044530 (1) | — |
| Q1 | 2 | `docs/authentication.md:1–1` | — | -0.038110 (2) | — |
| Q2 | 1 | `docs/release notes.md:1–3` | — | 0.044530 (1) | 0.016393 (1) |
| Q2 | 2 | `docs/authentication.md:1–1` | — | -0.038110 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/authentication.md:1–1` | — | 0.059807 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/release notes.md:1–3` | — | 0.000932 (2) | 0.016129 (2) |

##### `message` — FUNCTION_BODY_CHANGED

Change ID `0100f2540e35ff7ce6fd4baa2c0e4166fe555e88b30945a8b27e03f5c28f2693`. Base `src/old_name.py:2–2`. Head `src/new_name.py:2–2`.

Old source

~~~python
return 'before'
~~~

New source

~~~python
return 'after'
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `ded8cfede5c8c818d7040fe9eecf0906eb38bf2df9ec37674e941c0df465c737` | — |
| Q1 | `8ccdab6894178c24eb97d66e2b51d90c565cd42f35614988f42d74860eac766e` | 43/256 |
| Q2 | `8ccdab6894178c24eb97d66e2b51d90c565cd42f35614988f42d74860eac766e` | 43/256 |
| Q3 | `b097b8558f9560c5b847c6192e8471753bea2f25cd2750e74ebf9c1f45b51a5f` | 36/256 |

**Q0, Q1, Q2 query**

~~~text
-    return 'before'
+    return 'after'
src/old_name.py
src/new_name.py
 def message():
 # Rename demonstration retains this context.
~~~

Fields used include `hunk_1_removed_2`, `hunk_1_added_3`, `old_path`, `new_path`, `hunk_1_context_1`, `hunk_1_context_5`.

**Q3 query**

~~~text
message
Function body syntax changed.
src/old_name.py
src/new_name.py
function
body
return 'before'
return 'after'
~~~

Fields used include `qualified_name`, `category`, `old_path`, `new_path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | 1 | `docs/release notes.md:1–3` | 0.693147 (1) | — | — |
| Q1 | 1 | `docs/release notes.md:1–3` | — | 0.129837 (1) | — |
| Q1 | 2 | `docs/authentication.md:1–1` | — | 0.026200 (2) | — |
| Q2 | 1 | `docs/release notes.md:1–3` | 0.693147 (1) | 0.129837 (1) | 0.032787 (1) |
| Q2 | 2 | `docs/authentication.md:1–1` | — | 0.026200 (2) | 0.016129 (2) |
| Q3 | 1 | `docs/authentication.md:1–1` | — | 0.107486 (1) | 0.016393 (1) |
| Q3 | 2 | `docs/release notes.md:1–3` | — | 0.092791 (2) | 0.016129 (2) |

#### Phase 02 cited head documentation

`docs/authentication.md:1–1`, chunk `d5b210ee64667374a5d26e9200469e2bd300219ae7f9672d06d428277da609db`.

~~~text
Authentication tokens remain valid for one hour.
~~~

`docs/release notes.md:1–3`, chunk `cb33dd17dc6382a00b921ea3edcf7dbda6dc5ed9ae174cc7127abdcbe4e95fe2`.

~~~text
# Release notes

Initial demonstration notes.
~~~

#### Phase 05 source changes

##### `TOKEN_EXPIRY_MINUTES` — CONSTANT_VALUE_CHANGED

Change ID `9480ed819b9733c4ed7ff4fdc12b8c0f23a28ea7e11a596e420f2d969c977e4c`. Base `config/auth.py:1–1`. Head `config/auth.py:1–1`.

Old source

~~~python
TOKEN_EXPIRY_MINUTES = 60
~~~

New source

~~~python
TOKEN_EXPIRY_MINUTES = 15
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `7fa98a3d5b78aae803c5141f850c3330029bea588b09da8cb3c61c0626ad5164` | — |
| Q1 | `826ab7b392f0eaa564e453babdefa5dd6ddc95eea57422010533ebdb6e6fa4fa` | 31/256 |
| Q2 | `826ab7b392f0eaa564e453babdefa5dd6ddc95eea57422010533ebdb6e6fa4fa` | 31/256 |
| Q3 | `25244927330c24d5936c01c0f988d225a4567f8f75b4826be2094a39b73245b0` | 52/256 |

**Q0, Q1, Q2 query**

~~~text
-TOKEN_EXPIRY_MINUTES = 60
+TOKEN_EXPIRY_MINUTES = 15
config/auth.py
~~~

Fields used include `hunk_1_removed_1`, `hunk_1_added_2`, `path`.

**Q3 query**

~~~text
TOKEN_EXPIRY_MINUTES
Constant assignment changed.
from 60 to 15.
token expiry minutes
config/auth.py
assignment
value
TOKEN_EXPIRY_MINUTES = 60
TOKEN_EXPIRY_MINUTES = 15
~~~

Fields used include `qualified_name`, `category`, `literal_transition`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | 1 | `docs/c-updated.md:1–1` | 6.474730 (1) | — | — |
| Q0 | 2 | `docs/a-explicit-stale.md:1–1` | 5.793660 (2) | — | — |
| Q0 | 3 | `docs/g-unrelated-number.md:1–1` | 1.158732 (3) | — | — |
| Q1 | 1 | `docs/c-updated.md:1–1` | — | 0.620258 (1) | — |
| Q1 | 2 | `docs/a-explicit-stale.md:1–1` | — | 0.569182 (2) | — |
| Q1 | 3 | `docs/b-semantic-only.md:1–1` | — | 0.486981 (3) | — |
| Q1 | 4 | `docs/f-internal.md:1–1` | — | 0.222498 (4) | — |
| Q1 | 5 | `docs/g-unrelated-number.md:1–1` | — | 0.199083 (5) | — |
| Q2 | 1 | `docs/c-updated.md:1–1` | 6.474730 (1) | 0.620258 (1) | 0.032787 (1) |
| Q2 | 2 | `docs/a-explicit-stale.md:1–1` | 5.793660 (2) | 0.569182 (2) | 0.032258 (2) |
| Q2 | 3 | `docs/g-unrelated-number.md:1–1` | 1.158732 (3) | 0.199083 (5) | 0.031258 (3) |
| Q2 | 4 | `docs/b-semantic-only.md:1–1` | — | 0.486981 (3) | 0.015873 (4) |
| Q2 | 5 | `docs/f-internal.md:1–1` | — | 0.222498 (4) | 0.015625 (5) |
| Q3 | 1 | `docs/c-updated.md:1–1` | 7.063568 (1) | 0.621748 (1) | 0.032787 (1) |
| Q3 | 2 | `docs/a-explicit-stale.md:1–1` | 6.366838 (2) | 0.558082 (2) | 0.032258 (2) |
| Q3 | 3 | `docs/g-unrelated-number.md:1–1` | 1.158732 (3) | 0.187401 (4) | 0.031498 (3) |
| Q3 | 4 | `docs/e-removed.md:1–1` | 0.558330 (4) | 0.104153 (6) | 0.030777 (4) |
| Q3 | 5 | `docs/f-internal.md:1–1` | 0.544232 (5) | 0.178251 (5) | 0.030769 (5) |

##### `calculate_payload_size` — FUNCTION_BODY_CHANGED

Change ID `490b4cce493af84f1c8d990d3baab6d8572e4805cbc43a1486498d4924af8082`. Base `src/features.py:5–6`. Head `src/features.py:2–2`.

Old source

~~~python
size = len(payload)
    return size
~~~

New source

~~~python
return len(payload)
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `8d86e1beb40f43c4adeeed62b0ca1850356c51c2c68c08905e70b250d099c1ef` | — |
| Q1 | `26846c2fda286301b2c3a1ea912470b2d92dfac7469db0dab62d3f6d1650cfe8` | 51/256 |
| Q2 | `26846c2fda286301b2c3a1ea912470b2d92dfac7469db0dab62d3f6d1650cfe8` | 51/256 |
| Q3 | `89b30b8885bb1b9267a41c763847913d229df30cf69422b7232a43bd4beaa91e` | 37/256 |

**Q0, Q1, Q2 query**

~~~text
-    size = len(payload)
+    return len(payload)
src/features.py
-    return size
-def issue_legacy_session():
-    return 'session'
-
 def calculate_payload_size(payload):
~~~

Fields used include `hunk_1_removed_5`, `hunk_1_added_7`, `path`, `hunk_1_removed_6`, `hunk_1_removed_1`, `hunk_1_removed_2`, `hunk_1_removed_3`, `hunk_1_context_4`.

**Q3 query**

~~~text
calculate_payload_size
Function body syntax changed.
calculate payload size
src/features.py
function
body
size = len(payload)
    return size
return len(payload)
~~~

Fields used include `qualified_name`, `category`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`, `new_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | 1 | `docs/e-removed.md:1–1` | 7.213647 (1) | — | — |
| Q0 | 2 | `docs/f-internal.md:1–1` | 7.047721 (2) | — | — |
| Q1 | 1 | `docs/f-internal.md:1–1` | — | 0.605756 (1) | — |
| Q1 | 2 | `docs/e-removed.md:1–1` | — | 0.230514 (2) | — |
| Q1 | 3 | `docs/a-explicit-stale.md:1–1` | — | 0.208874 (3) | — |
| Q1 | 4 | `docs/c-updated.md:1–1` | — | 0.190847 (4) | — |
| Q1 | 5 | `docs/b-semantic-only.md:1–1` | — | 0.120080 (5) | — |
| Q2 | 1 | `docs/e-removed.md:1–1` | 7.213647 (1) | 0.230514 (2) | 0.032522 (1) |
| Q2 | 2 | `docs/f-internal.md:1–1` | 7.047721 (2) | 0.605756 (1) | 0.032522 (2) |
| Q2 | 3 | `docs/a-explicit-stale.md:1–1` | — | 0.208874 (3) | 0.015873 (3) |
| Q2 | 4 | `docs/c-updated.md:1–1` | — | 0.190847 (4) | 0.015625 (4) |
| Q2 | 5 | `docs/b-semantic-only.md:1–1` | — | 0.120080 (5) | 0.015385 (5) |
| Q3 | 1 | `docs/f-internal.md:1–1` | 7.047721 (1) | 0.640477 (1) | 0.032787 (1) |
| Q3 | 2 | `docs/c-updated.md:1–1` | — | 0.125642 (2) | 0.016129 (2) |
| Q3 | 3 | `docs/a-explicit-stale.md:1–1` | — | 0.120646 (3) | 0.015873 (3) |
| Q3 | 4 | `docs/g-unrelated-number.md:1–1` | — | 0.114263 (4) | 0.015625 (4) |
| Q3 | 5 | `docs/b-semantic-only.md:1–1` | — | 0.067377 (5) | 0.015385 (5) |

##### `issue_legacy_session` — FUNCTION_REMOVED

Change ID `19c22250abb2faae7b787f6a8a9e3cd4edc7d85e39ec67e84b104bf79cd685aa`. Base `src/features.py:1–2`. Head —.

Old source

~~~python
def issue_legacy_session():
    return 'session'
~~~

| Mode | Query ID or failure | Model tokens |
| --- | --- | ---: |
| Q0 | `7b80d1caca4844cbb34c6ea6d5fc448b79794ab18bc8146807403bb53aec71e8` | — |
| Q1 | `fef7fc34ab9b6e0e4fee2c4ea18b2420d5c4807c49b8ee75bc11b57f6ea7d825` | 51/256 |
| Q2 | `fef7fc34ab9b6e0e4fee2c4ea18b2420d5c4807c49b8ee75bc11b57f6ea7d825` | 51/256 |
| Q3 | `145d2e766c0ef5ac9e4ccc2516961b17dd5fd01f8c82e2b605ac6d860d89ebd7` | 66/256 |

**Q0, Q1, Q2 query**

~~~text
-def issue_legacy_session():
+    return len(payload)
src/features.py
-    return 'session'
-
-    size = len(payload)
-    return size
 def calculate_payload_size(payload):
~~~

Fields used include `hunk_1_removed_1`, `hunk_1_added_7`, `path`, `hunk_1_removed_2`, `hunk_1_removed_3`, `hunk_1_removed_5`, `hunk_1_removed_6`, `hunk_1_context_4`.

**Q3 query**

~~~text
issue_legacy_session
Function definition removed.
old property (structure): {"decorators": [], "kind": "FUNCTION", "parameters": []}
issue legacy session
src/features.py
function
binding
def issue_legacy_session():
    return 'session'
~~~

Fields used include `qualified_name`, `category`, `old_property`, `normalized_identifier`, `path`, `symbol_type`, `property_name`, `old_excerpt`.

| Mode | Rank | Head document | BM25 | Cosine | RRF |
| --- | ---: | --- | ---: | ---: | ---: |
| Q0 | 1 | `docs/e-removed.md:1–1` | 7.213647 (1) | — | — |
| Q0 | 2 | `docs/f-internal.md:1–1` | 7.047721 (2) | — | — |
| Q1 | 1 | `docs/f-internal.md:1–1` | — | 0.544369 (1) | — |
| Q1 | 2 | `docs/e-removed.md:1–1` | — | 0.324254 (2) | — |
| Q1 | 3 | `docs/a-explicit-stale.md:1–1` | — | 0.242555 (3) | — |
| Q1 | 4 | `docs/c-updated.md:1–1` | — | 0.212312 (4) | — |
| Q1 | 5 | `docs/b-semantic-only.md:1–1` | — | 0.156424 (5) | — |
| Q2 | 1 | `docs/e-removed.md:1–1` | 7.213647 (1) | 0.324254 (2) | 0.032522 (1) |
| Q2 | 2 | `docs/f-internal.md:1–1` | 7.047721 (2) | 0.544369 (1) | 0.032522 (2) |
| Q2 | 3 | `docs/a-explicit-stale.md:1–1` | — | 0.242555 (3) | 0.015873 (3) |
| Q2 | 4 | `docs/c-updated.md:1–1` | — | 0.212312 (4) | 0.015625 (4) |
| Q2 | 5 | `docs/b-semantic-only.md:1–1` | — | 0.156424 (5) | 0.015385 (5) |
| Q3 | 1 | `docs/e-removed.md:1–1` | 8.838065 (1) | 0.525712 (1) | 0.032787 (1) |
| Q3 | 2 | `docs/a-explicit-stale.md:1–1` | — | 0.170277 (2) | 0.016129 (2) |
| Q3 | 3 | `docs/b-semantic-only.md:1–1` | — | 0.143469 (3) | 0.015873 (3) |
| Q3 | 4 | `docs/c-updated.md:1–1` | — | 0.109755 (4) | 0.015625 (4) |
| Q3 | 5 | `docs/d-unrelated.md:1–1` | — | 0.061722 (5) | 0.015385 (5) |

#### Phase 05 cited head documentation

`docs/a-explicit-stale.md:1–1`, chunk `807267535a5ffc51b70fad8f247f04d993f463b1edc9eaddd4909cf1276fd760`.

~~~text
TOKEN_EXPIRY_MINUTES defaults to 60.
~~~

`docs/b-semantic-only.md:1–1`, chunk `f5efbdb018167cd03ee2751173a5cb3cd2cab4eaf7a8c38992cdf04aaa7e98dd`.

~~~text
Authentication tokens remain valid for one hour.
~~~

`docs/c-updated.md:1–1`, chunk `7d2707d1b6140c422db0c9f40f69b40730e1cc131c94b6ac3d167bdfda83fc36`.

~~~text
TOKEN_EXPIRY_MINUTES defaults to 15.
~~~

`docs/d-unrelated.md:1–1`, chunk `706dfa5a9ec4f1abd0aef8377322a2d7c486a3f745daca7d92d40428fea3339f`.

~~~text
User profiles support custom avatars.
~~~

`docs/e-removed.md:1–1`, chunk `5e98f3c6a3d7fdab017182d1e57ccb18637ab2762e9fbee01c5b51f3e912c666`.

~~~text
Call `issue_legacy_session` to open a session.
~~~

`docs/f-internal.md:1–1`, chunk `98203aba2bf5a80f320c33a111a1d7dd0ef0dd439a563f174d9ac101b2cb6ff8`.

~~~text
Use `calculate_payload_size` to get the payload length.
~~~

`docs/g-unrelated-number.md:1–1`, chunk `bacd59d5a356dc1b86a4bdb6007d482aec01f4321b68b2b7a588c219f04564c5`.

~~~text
Import jobs time out after 60 seconds.
~~~

### B0 regressions

| Runtime | Fixture | Changes | Matched | Candidates | Findings | Complete | IDs/order stable with rules off |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| Windows | Phase 02 | 6 | 0 | 0 | 0 | True | True |
| Windows | Phase 05 | 3 | 3 | 4 | 2 | True | True |
| Linux | Phase 02 | 6 | 0 | 0 | 0 | True | True |
| Linux | Phase 05 | 3 | 3 | 4 | 2 | True | True |

The Phase 02 B0 outcomes are six `NO_MATCH` records. Phase 05's two findings retain the explicit stale literal and removed-symbol evidence. Retrieval results above include evidence for later verification and carry no contradiction field.

### Response example

Field projection from the actual Phase 05 Q3 response. Each ID participates in the same join as the full response.

~~~json
{
  "repository_id": "scenarios",
  "base_sha": "5709cfea477aab322b288e9338ad6a54f801a4b1",
  "head_sha": "1e1f1cefb40fba148841fe52a74726310f3d32b1",
  "query_strategy": "STRUCTURED_DELTA",
  "retrieval_mode": "HYBRID",
  "preview_complete": true,
  "changes": [
    {
      "change_id": "9480ed819b9733c4ed7ff4fdc12b8c0f23a28ea7e11a596e420f2d969c977e4c",
      "qualified_name": "TOKEN_EXPIRY_MINUTES",
      "old_evidence": {
        "commit_sha": "5709cfea477aab322b288e9338ad6a54f801a4b1",
        "path": "config/auth.py",
        "start_line": 1,
        "end_line": 1,
        "start_byte_column": 0,
        "end_byte_column": 25,
        "excerpt": "TOKEN_EXPIRY_MINUTES = 60",
        "content_hash": "e3f99140920eb9f468407fdc7a76e860a16a5753837a82e508587876801775a1"
      },
      "new_evidence": {
        "commit_sha": "1e1f1cefb40fba148841fe52a74726310f3d32b1",
        "path": "config/auth.py",
        "start_line": 1,
        "end_line": 1,
        "start_byte_column": 0,
        "end_byte_column": 25,
        "excerpt": "TOKEN_EXPIRY_MINUTES = 15",
        "content_hash": "61ffd1cc99ca2a847a3e07da1fa8dd0d60d3bb741c517c67038ea2ca9a38b090"
      }
    }
  ],
  "queries": [
    {
      "query_id": "25244927330c24d5936c01c0f988d225a4567f8f75b4826be2094a39b73245b0",
      "change_id": "9480ed819b9733c4ed7ff4fdc12b8c0f23a28ea7e11a596e420f2d969c977e4c",
      "text": "TOKEN_EXPIRY_MINUTES\nConstant assignment changed.\nfrom 60 to 15.\ntoken expiry minutes\nconfig/auth.py\nassignment\nvalue\nTOKEN_EXPIRY_MINUTES = 60\nTOKEN_EXPIRY_MINUTES = 15",
      "model_tokens": 52
    }
  ],
  "candidates": [
    {
      "change_id": "9480ed819b9733c4ed7ff4fdc12b8c0f23a28ea7e11a596e420f2d969c977e4c",
      "query_ids": [
        "25244927330c24d5936c01c0f988d225a4567f8f75b4826be2094a39b73245b0"
      ],
      "chunk_id": "7d2707d1b6140c422db0c9f40f69b40730e1cc131c94b6ac3d167bdfda83fc36",
      "rank": 1,
      "lexical_score": 7.0635678273058025,
      "semantic_score": 0.6217483265926494,
      "rrf_score": 0.03278688524590164
    }
  ],
  "documents": [
    {
      "chunk_id": "7d2707d1b6140c422db0c9f40f69b40730e1cc131c94b6ac3d167bdfda83fc36",
      "path": "docs/c-updated.md",
      "heading_path": [],
      "start_line": 1,
      "end_line": 1,
      "source_content": "TOKEN_EXPIRY_MINUTES defaults to 15.\n"
    }
  ]
}
~~~

## Interpretation and readiness

For the change to `TOKEN_EXPIRY_MINUTES` in the seven-document fixture, the paraphrased target was fourth with Q2 and absent from the Q3 top five. Q3 returned the corrected documentation at rank one and the unrelated numeric example at rank three. That same paraphrased document appeared under other Q3 changes, which illustrates why candidate ranks must be evaluated per source change. In the smaller fixture Q1, Q2 and Q3 all put the target first and Q0 omitted it. The run preserves these misses and does not establish an advantage for either query strategy.

~~~text
one pinned comparison -> classified source records + original Git hunks
one pinned head ingestion -> one bounded reusable corpus
one eligible source change -> one generated, bounded query
one query ranking -> change/chunk links with exact historical evidence
~~~

The Phase 07 endpoint supplies ranked evidence for Phase 08. Its rankings are relevance signals, and claim verification remains a later stage.
