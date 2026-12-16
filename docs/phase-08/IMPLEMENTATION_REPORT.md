# Phase 08 implementation report

## Recovered baseline

Foundation `059bf1366a47596e4422a7b3071521ce0482c002` already has provider-backed temporal extraction and verification. It selects candidate Markdown, verifies exact quotations and source spans at pinned revisions, and classifies changes in support. The existing end-to-end and oracle endpoints depend on the optional local Ollama provider. The interrupted work adds a separate deterministic path for an explicit typed claim. The existing baseline SHA record and Git/release policy edits were preserved.

## Implementation

- `POST /api/v1/repositories/{repository_id}/analysis/verify/claim` resolves an authorized repository and both revision IDs. Bounded Git tree comparison finds a detected rename without generating file patches. It reads the selected source independently at base and target.
- `SnapshotEvidence` centralizes authorized, size-bounded snapshot reads and exact reference validation. The deterministic result uses an identified, revision-scoped source locator and a normalized observation. It returns neither arbitrary source excerpts nor the expected value.
- `verify_revision` and `compare_claim` in `app/detection/deterministic_claims.py` expose model-independent assessment and comparison. The legacy `ClaimVerification.claim_status` property maps provider abstentions and out-of-scope decisions to `UNKNOWN` for internal callers without changing existing serialized fields.
- The legacy verifier checks bundle revision and citation spans before dispatching evidence to the provider and excludes recognized credential-shaped excerpts, selections and model reasoning. These checks guard the supported paths. They cannot identify every possible secret format, so authorized repositories remain operator-controlled.
- The resumed work covered a renamed symbol as an explicit test case. A missing direct declaration can refute a presence assertion after a successful module read and parse. A renamed or missing constant yields uncertainty about its value.

| Component | Paths |
| --- | --- |
| Internal types and status adapter | `backend/app/schemas/verification.py` |
| Static declaration verification and transitions | `backend/app/detection/deterministic_claims.py` |
| Git tree deltas and snapshot evidence | `backend/app/changes/change_service.py`, `backend/app/detection/verification_evidence.py` |
| Service, existing model admission checks, and API | `backend/app/analysis/verification_service.py`, `backend/app/detection/contradiction_verifier.py`, `backend/app/api/repositories.py` |
| Synthetic tests | `backend/tests/unit/test_deterministic_claims.py`, `backend/tests/integration/test_deterministic_verification.py` |

## Research relationship

The maintained research specification proposes deterministic evidence checks with explicit uncertainty for candidate documentation validation. It separately describes independent derivation, identity alignment and coverage of obligations. This phase implements one supporting claim-verification component. Future work can call this component after independently establishing which requirements apply and which textual assertions correspond to them. It cannot measure missing documentation or VDRD requirement transitions from the absence of a claim.

Six selected declaration categories are supported within the documented grammar. Dynamic execution, semantic interpretation of arbitrary prose, complete PEP 440 equivalence, and repository-wide coverage remain outside its evidence. Candidate selection and the legacy provider's semantic judgments have separate failure boundaries.

[Verification contract](VERIFICATION_CONTRACT.md) · [Test results](TEST_RESULTS.md) · [Engineering metrics](ENGINEERING_METRICS.json) · [Research specification](../research/RESEARCH_SPECIFICATION.md)

## Git checkpoint

Proposed message is `feat(verification): add deterministic revision-aware temporal claim verification`. The explicit candidate list is:

- `backend/app/analysis/verification_service.py`
- `backend/app/api/repositories.py`
- `backend/app/changes/change_service.py`
- `backend/app/detection/contradiction_verifier.py`
- `backend/app/detection/deterministic_claims.py`
- `backend/app/detection/verification_evidence.py`
- `backend/app/schemas/verification.py`
- `backend/tests/integration/test_deterministic_verification.py`
- `backend/tests/unit/test_deterministic_claims.py`
- `docs/audit/phase-07a/RESEARCH_TRACEABILITY_MATRIX.md`
- `docs/phase-08/ENGINEERING_METRICS.json`
- `docs/phase-08/IMPLEMENTATION_REPORT.md`
- `docs/phase-08/TEST_RESULTS.md`
- `docs/phase-08/VERIFICATION_CONTRACT.md`

The pre-existing unstaged policy update in `AGENTS.md` and the local foundation SHA confirmation in `docs/audit/phase-07c/GIT_BASELINE_VERIFICATION.md` need separate review. Private research artifacts, historical container configuration, virtual environments, verification artifacts, model caches and generated fixtures stay local.

The publication branch uses a sanitized foundation with the same verified application, tests and lock. Private research filenames, recorded machine paths and private contact metadata are excluded from the publication commits. The branch awaits separate push approval.

Existing ignore rules cover generated fixtures, local models and research artifacts.
