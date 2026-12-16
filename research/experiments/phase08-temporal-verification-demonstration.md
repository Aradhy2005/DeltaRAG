# Phase 08 temporal verification execution record

**Status.** The verification pipeline has been implemented and exercised with scoped synthetic contract tests. Genuine generative verification remains pending. The workstation had no reachable local Ollama endpoint and no installed Ollama CLI or local model manifests. The Windows loopback verification route returned the expected HTTP 503. No generative weights were downloaded, and no repository content was sent to a model service. The existing MiniLM retriever is a separate model and was verified independently.

## Review and implementation

The review covered AGENTS.md, the README, engineering and algorithm guides, Phase 06/07 work, experimental controls, and temporal evidence sections of the [research specification](../../docs/research/RESEARCH_SPECIFICATION.md). The implementation reuses the existing pinned Git comparison, AST records, documentation ingestion, bounded indexes and ranker. B0 and the Phase 07 query builders and retrieval rankings were preserved.

| File | Responsibility |
| --- | --- |
| `backend/app/providers/llm.py` | Optional Ollama settings and transport, local model manifest check, structured JSON, byte/token bounds, socket deadlines and bounded retries. |
| `backend/app/detection/verification_evidence.py` | Reads only the authorized commit pair, validates quotation and AST coordinates, aligns claims, and builds source/diff/context/usage bundles. |
| `backend/app/detection/contradiction_verifier.py` | Versioned prompts, structured-output validation, citation and behavior guards, request-local model response reuse and the deterministic temporal table. |
| `backend/app/analysis/verification_service.py` | Coordinates selection, extraction, independent verification, oracle diagnostics, reporting and request limits. |
| `backend/app/schemas/verification.py` | Typed requests, claims, citations, judgments, findings, configuration and HTTP previews. |
| `backend/app/api/verification.py` | Separate response-byte preview with complete finding/evidence units. |
| `scripts/create_verification_demo.py` | Creates a new synthetic A–J repository with two real commits and refuses an existing directory. |
| `scripts/run_temporal_verification_demo.py` | Reproduces genuine local variants or oracle selection and can preserve raw model outputs for this synthetic fixture. |
| `backend/tests/unit/test_temporal_verifier.py` | Tests all unchanged-state pairs, lifecycle policies, strict schemas, local authorization and provider bounds. |
| `backend/tests/integration/test_verification_workflow.py` | Tests the A–J contract, isolation, evidence forgery, error paths, rank-bounded selection and the opt-in real Ollama path. |

The existing application/configuration, repository router and DeltaRAG service were extended for the new routes and shared pinned context. The test marker and local environment template were updated. The 65-entry dependency lock is reused. The README, architecture, algorithms, development guide, project status and research protocol carry the Phase 08 implementation and its limits.

## Provider and controls

The implementation uses Ollama's local `/api/chat` JSON schema feature, with temperature 0, seed 0, no tools, and prompt version **1.0.0**. The provider checks the configured local GGUF model's manifest and reports the digest returned by Ollama. This run did not load a generative model, so there is no loaded model digest, genuine response, token count or inference time to report. The example `qwen2.5:3b` is a 1.9 GB Q4_K_M model preparation option, with its own license requirements. Use an approved local service with cloud features disabled. [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Local-only mode](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) · [Example model](https://ollama.com/library/qwen2.5:3b)

Defaults include 12 candidate associations, three proposed claims per chunk, 36 total POST attempts counting retries, 25 seconds per inference attempt, 180 seconds for cooperative analysis checks, one retry per transient failure and one concurrent verification request. The input policy uses serialized bytes as a conservative token budget and verifies observed counts when the provider reports them. The default output limit is 512 model tokens. Each side admits 2,600 source evidence bytes by default. Historical reads are bounded and cached per request. An unchanged cached prompt result consumes no new model call. Missing token counts remain null.

## Evidence and decision flow

~~~text
authorize the repository and pin base and head
take bounded Phase 07 candidates, or explicit IDs on the oracle route
extract unique exact prose quotations from the selected committed text
align each quote using Git correspondence, exact text and conservative edit rules
validate the AST byte span; collect fixed same-snapshot excerpts
send only that side's claim and code to the configured model
validate the typed output and reread-backed evidence identifiers
classify the pair in Python when the lifecycle permits it
emit findings and separate processing and preview flags
~~~

The code handles exact unchanged quotations, unique same-heading numeric replacements, pure insertions, and pure deletions within selected documents. Duplicate text and broader paraphrases remain unaligned. Base and head assessments have isolated evidence. Updated documentation gets its own head assessment and the prior wording is assessed with base code. The table in the [algorithm documentation](../../docs/algorithms.md#implemented-temporal-claim-verification) defines all temporal cases. A syntax change to an isolated constant cannot settle a behavioral claim. Verification checks usage when the claim needs it and abstains when the supporting connection is absent. Numeric overlap with unrelated text does not establish support.

Citations must identify supplied source evidence in the same repository and revision. A reference reproduces its tracked path, exact offsets, line range and text from the pinned Git object. The model cannot supply a new file path or source line. The server records semantically decisive states only after citation and behavioral checks. Valid citations establish provenance and still require review of the model's interpretation.

## Synthetic fixtures and API

The A–J fixture lives separately at `demo_repos/phase08-verification`. The generated commits were `8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f` and `d3ad6a912d6ee51832fbf668986a9aaa79fc7873`. Its docs describe declared defaults, actual function-return syntax and isolated behavioral claims. The fixture includes an unrelated numeric example, duplicated historical wording, synchronized code/docs and a prompt injection line. It contains no expected results in its repository data.

~~~http
POST /api/v1/repositories/verification/analysis/verify
Content-Type: application/json
~~~

~~~json
{
  "base_revision": "8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f",
  "head_revision": "d3ad6a912d6ee51832fbf668986a9aaa79fc7873",
  "query_strategy": "UNSTRUCTURED_DELTA",
  "retrieval_mode": "LEXICAL",
  "verification_mode": "TEMPORAL",
  "top_k": 5
}
~~~

Actual Windows response for that request with the local provider configured and its service absent:

~~~json
{
  "error": {
    "code": "llm_unavailable",
    "message": "The local Ollama service is unavailable"
  }
}
~~~

The same server returned 200 for Phase 07 lexical analysis of this pair, producing nine structural records and 41 associations, and returned 404 for an unauthorized repository ID. OpenAPI listed both verification routes.

## Experimental boundaries and reproduction

B1, B3, B4 and D1 select the shared head-only verifier with their respective Phase 07 rankers. D2 uses the same structured hybrid ranker as D1 with independent base/head assessments. These are executable configurations when a model is prepared. Their genuine results remain pending. B2 direct bounded analysis and D3/D4 adaptive investigation remain future work. Oracle candidate verification is a separate labeled diagnostic and has no retrieval score. The verifier cannot recover a document that was absent from a particular change's candidate list. This preserves the prior Phase 07 observation that Q3 missed the larger fixture's authentication target at five for the token-expiry change.

The [PowerShell and Linux runbook](../../docs/development-guide.md#temporal-verification) includes exact model setup, API requests, variant commands and opt-in execution. Future investigation may gather missing definitions or resolve ambiguous usage. The present evidence policy is fixed and bounded. It does not establish comprehensive program-level causality or benchmark accuracy.

## Observed A–J contract outcomes

A scripted test double proposed claims and per-side assessments. The production alignment, citation and temporal logic produced the outcomes below against the committed A–J fixture. These are engineering checks and contain no genuine generative assessments.

| Case | Quotation | Lifecycle | Base | Head | Temporal result |
| --- | --- | --- | --- | --- | --- |
| A | PAGE_SIZE defaults to 20. | UNCHANGED | SUPPORTED | CONTRADICTED | NEWLY_INTRODUCED_DRIFT |
| B | MAX_RETRIES defaults to 7. | UNCHANGED | CONTRADICTED | CONTRADICTED | PRE_EXISTING_DRIFT |
| C | MAX_EXPORT_ROWS defaults to 50. | UNCHANGED | CONTRADICTED | SUPPORTED | RESOLVED_DRIFT |
| D | CACHE_TTL_SECONDS defaults to 15. | MODIFIED | SUPPORTED | SUPPORTED | NO_DETECTED_DRIFT (synchronized update) |
| E | The search page displays 20 products. | UNCHANGED | NOT_APPLICABLE | NOT_APPLICABLE | NOT_APPLICABLE |
| F | Authentication tokens remain valid for one hour. | UNCHANGED | INSUFFICIENT_EVIDENCE (policy) | INSUFFICIENT_EVIDENCE (policy) | INSUFFICIENT_EVIDENCE |
| G | Sessions remain valid for 60 minutes. | UNCHANGED | SUPPORTED | CONTRADICTED | NEWLY_INTRODUCED_DRIFT |
| H | The api_status function returns "ready". | UNCHANGED | SUPPORTED | SUPPORTED | NO_DETECTED_DRIFT |
| I | QUEUE_SIZE defaults to 7. | UNALIGNED | — | CONTRADICTED | INSUFFICIENT_EVIDENCE |
| J | BATCH_SIZE defaults to 8. | UNCHANGED | SUPPORTED | CONTRADICTED | NEWLY_INTRODUCED_DRIFT |

The scripted run selected 10 oracle pairs and accepted 10 claims. It rejected the injected instruction, recorded 2 uncertain temporal results, and issued 30 test-double calls. The rejected quotation made the report incomplete. The F claim abstained despite the test double attempting a decisive answer. No test-double token count is used as a real-model measurement.

Prompt SHA-256 values from the implemented templates

- extraction `1ecda92e3666ef2dfa8966701e860caac51bc1ef577d541f7c31e9378cd65e82`
- verification `67c0174075dc896d74aeb6a94f7589f5d4e9f916d8e2ee92b9102d51db4a980b`

### Test-double response projection

A real report has the same shape. This projection is from the observed oracle contract run with the test double and preserves one verified historical citation on each side.

~~~json
{
  "repository_id": "verification",
  "base_sha": "8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f",
  "head_sha": "d3ad6a912d6ee51832fbf668986a9aaa79fc7873",
  "evaluation": "ORACLE_CANDIDATES",
  "verification_mode": "TEMPORAL",
  "model": {
    "provider": "scripted-test-double",
    "model": "fixture-only",
    "revision": null,
    "temperature": 0.0,
    "max_input_tokens": 8192,
    "max_output_tokens": 512,
    "timeout_seconds": 10.0,
    "retries": 0
  },
  "findings": [
    {
      "finding_id": "d96a8355d9733babd91390134124d48645ed0576d6ba5e5fa4d06368dd587392",
      "change_id": "643698866c21c01f30cc16381d1d0d8210b193f7c1051684cb85de2dfe69cf0c",
      "chunk_id": "bba5bd8034d6c448fe7f1b80415e32c758b0d97a166c888f5688f84d614ba2ef",
      "classification": "NEWLY_INTRODUCED_DRIFT",
      "claim": {
        "claim_id": "8792733e35c7c28fa51392305bcb3bd04101c3f3c0444eff571ca499cf503c7f",
        "chunk_id": "bba5bd8034d6c448fe7f1b80415e32c758b0d97a166c888f5688f84d614ba2ef",
        "category": "DECLARATION",
        "quotation": {
          "evidence_id": "bd22a649be79fc4a9c82daed111527fe16d543d525fcbf75495d2e2d68426b48",
          "repository_id": "verification",
          "commit_sha": "d3ad6a912d6ee51832fbf668986a9aaa79fc7873",
          "path": "docs/a.md",
          "start_line": 1,
          "end_line": 1,
          "start_offset": 0,
          "end_offset": 25,
          "content": "PAGE_SIZE defaults to 20.",
          "evidence_type": "DOCUMENTATION"
        }
      },
      "base_verification": {
        "claim_id": "d3766e831cee3dd11f0b6c930ce7792c2b295baaccbd9769d12aa03a0447ead1",
        "verification_state": "SUPPORTED",
        "supporting_evidence_ids": [
          "75de61b70fa65dc880bca9394a339946ce55e6b6a61304fe716fc5d73ae4a650"
        ],
        "contradicting_evidence_ids": [],
        "concise_reason": "The scripted test evaluated the requested evidence.",
        "missing_evidence": [],
        "limitations": [],
        "commit_sha": "8c83487ab946d47c5ea89b93f55fcfe91f6e8c9f",
        "assessed_by": "MODEL",
        "citations_validated": true
      },
      "head_verification": {
        "claim_id": "8792733e35c7c28fa51392305bcb3bd04101c3f3c0444eff571ca499cf503c7f",
        "verification_state": "CONTRADICTED",
        "supporting_evidence_ids": [],
        "contradicting_evidence_ids": [
          "baf5f2ede2cf92f36be803038761d17ac17891e068035283d93b7d402659a65c"
        ],
        "concise_reason": "The scripted test evaluated the requested evidence.",
        "missing_evidence": [],
        "limitations": [],
        "commit_sha": "d3ad6a912d6ee51832fbf668986a9aaa79fc7873",
        "assessed_by": "MODEL",
        "citations_validated": true
      }
    }
  ]
}
~~~

## Verification checks

| Check | Observed result |
| --- | --- |
| Offline lock validation | Passed, 65 entries |
| Ruff format and lint | Passed, 85 Python files |
| Strict MyPy | Passed for 85 files with managed CPython during the implementation checks |
| Complete Linux default suite | 208 passed, 3 model-dependent skips, 45.41 seconds |
| Opt-in existing MiniLM suite | 2 passed on Linux with the pinned embedding model, 209 deselected |
| Windows base-only Phase 08 tests | 34 passed and the genuine LLM case skipped, 152.14 seconds |
| New Windows loopback API | Safe local-provider unavailability, authorization and OpenAPI checks passed |
| Git diff, Markdown links, scoped credential markers | Diff and link checks passed. The scoped scan located no credential markers. |

The verified engineering interface is available for controlled experiments once a prepared local Ollama model is available. Phase 09 has a stable missing-evidence boundary, with genuine generative verification and real-world temporal evaluation still pending.
