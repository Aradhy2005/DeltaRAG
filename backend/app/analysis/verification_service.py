from dataclasses import dataclass
from hashlib import sha256
from itertools import islice
from threading import BoundedSemaphore
from time import monotonic, perf_counter

from app.analysis.deltarag_service import DeltaRAGService
from app.detection.contradiction_verifier import (
    EXTRACT,
    PROMPT_VERSION,
    VERIFY,
    VerificationCalls,
    classify,
    policy,
)
from app.detection.deterministic_claims import MAX_CLAIM_SOURCE_BYTES, compare_claim
from app.detection.verification_evidence import (
    PinnedEvidence,
    SnapshotEvidence,
    align_claim,
    credential_text,
    identity,
    removed_fragments,
    sensitive_locator,
    source_bundle,
)
from app.ingestion.exceptions import RepositoryError
from app.ingestion.repository_service import validate_snapshot_path
from app.providers.llm import LLMFailure, LLMLimit, LLMProvider, LLMSettings, LLMTimeout
from app.retrieval.retrieval_service import ingestion_request
from app.schemas.changes import ChangeStatus
from app.schemas.deltarag import ChangeCandidate
from app.schemas.documentation import DocumentationChunk
from app.schemas.semantic_changes import StructuredChange
from app.schemas.verification import (
    ClaimComparison,
    ClaimLifecycle,
    ClaimVerification,
    CompareClaimRequest,
    DocumentationClaim,
    DocumentationImpactReport,
    EvidenceBundle,
    EvidenceReference,
    OracleVerificationRequest,
    TemporalFinding,
    TemporalState,
    VerificationMode,
    VerificationRequest,
    VerificationState,
    VerificationSummary,
)

MAX_REMOVED_GROUPS = 2
HANDLED_FAILURES = (LLMFailure, LLMLimit, LLMTimeout, ValueError)
PROMPT_HASHES = {
    "extraction": sha256(EXTRACT.encode()).hexdigest(),
    "verification": sha256(VERIFY.encode()).hexdigest(),
}


class InvalidVerificationSelection(RepositoryError):
    pass


class VerificationBusy(RepositoryError):
    pass


@dataclass
class WorkState:
    skipped: int = 0
    failed: int = 0
    limited: bool = False


class VerificationService:
    def __init__(
        self, retrieval: DeltaRAGService, provider: LLMProvider, settings: LLMSettings
    ) -> None:
        self.retrieval = retrieval
        self.provider = provider
        self.settings = settings
        self.slots = BoundedSemaphore(settings.concurrency)

    def compare_selected_claim(
        self, repository_id: str, request: CompareClaimRequest
    ) -> ClaimComparison:
        path = request.claim.path
        validate_snapshot_path(path)
        repositories = self.retrieval.changes.repositories
        root = repositories.open(repository_id)
        base = repositories.resolve_revision(root, request.base_revision)
        head = (
            base
            if request.base_revision == request.head_revision
            else repositories.resolve_revision(root, request.head_revision)
        )
        changes, _ = self.retrieval.changes.git_changes.tree_changes_pinned(root, base, head)
        base_path = next(
            (
                change.old_path
                for change in changes
                if change.status == ChangeStatus.RENAMED
                and change.new_path == path
                and change.old_path is not None
            ),
            path,
        )
        reader = SnapshotEvidence(
            repositories, root, repository_id, base, head, max_blob_bytes=MAX_CLAIM_SOURCE_BYTES
        )
        return compare_claim(reader, request.claim, base_path)

    def analyze(
        self, repository_id: str, request: VerificationRequest
    ) -> DocumentationImpactReport:
        if not self.slots.acquire(blocking=False):
            raise VerificationBusy("Local verification capacity is busy")
        try:
            return self._analyze(repository_id, request)
        finally:
            self.slots.release()

    def _analyze(
        self, repository_id: str, request: VerificationRequest
    ) -> DocumentationImpactReport:
        started = perf_counter()
        deadline = monotonic() + self.settings.max_duration_seconds
        root, comparison = self.retrieval.pin(repository_id, request)
        model = self.provider.ready(deadline)
        reader = PinnedEvidence(
            self.retrieval.changes.repositories, root, repository_id, comparison
        )
        upstream = None
        candidates: list[ChangeCandidate] = []
        selected: list[tuple[StructuredChange, DocumentationChunk, ChangeCandidate | None]]
        if isinstance(request, OracleVerificationRequest):
            structural = self.retrieval.changes.analyze_comparison(
                root, repository_id, comparison, request.configuration.analysis
            )
            docs = self.retrieval.retrieval.documentation.ingest_pinned(
                root,
                repository_id,
                comparison.head_sha,
                ingestion_request(comparison.head_sha, request.configuration.retrieval),
            )
            change_map = {change.change_id: change for change in structural.changes}
            document_map = {chunk.chunk_id: chunk for chunk in docs.chunks}
            keys = list(
                dict.fromkeys((item.change_id, item.chunk_id) for item in request.selections)
            )
            if any(change not in change_map or chunk not in document_map for change, chunk in keys):
                raise InvalidVerificationSelection(
                    "Oracle IDs must identify observed changes and chunks in the pinned snapshots"
                )
            selected = [(change_map[change], document_map[chunk], None) for change, chunk in keys]
            upstream_complete = structural.summary.complete and docs.summary.complete
        else:
            upstream = self.retrieval.analyze_pinned(
                repository_id, root, comparison, request, started
            )
            change_map = {change.change_id: change for change in upstream.changes}
            document_map = {chunk.chunk_id: chunk for chunk in upstream.documents}
            candidates = sorted(upstream.candidates, key=lambda item: item.rank)
            selected = [
                (change_map[candidate.change_id], document_map[candidate.chunk_id], candidate)
                for candidate in candidates
            ]
            upstream_complete = upstream.summary.complete

        calls = VerificationCalls(self.provider, self.settings, deadline)
        state = WorkState(limited=len(selected) > self.settings.max_candidates)
        findings: list[TemporalFinding] = []
        stop = self.settings.max_candidates
        if monotonic() >= deadline:
            state.limited = True
            stop = 0
        seen: set[tuple[str, str]] = set()
        extracted: set[str] = set()
        # Cache extraction by exact chunk and origin, distinct from per-change source verification.
        cache: dict[str, list[DocumentationClaim]] = {}
        failed_candidates = 0
        for change, chunk, candidate in selected[:stop]:
            prior_failures = state.failed
            try:
                if (
                    sensitive_locator(change.qualified_name)
                    or credential_text(change.model_dump_json())
                    or any(
                        side is not None
                        and (sensitive_locator(side.path) or credential_text(side.excerpt or ""))
                        for side in (change.old_evidence, change.new_evidence)
                    )
                ):
                    raise ValueError("Credential-bearing changes are outside verification scope")
                evidence = reader.chunk(chunk)
                claims = self._extract(reader, calls, evidence, chunk.chunk_id, cache, state)
                for claim in claims:
                    extracted.add(claim.claim_id)
                    pair = change.change_id, claim.claim_id
                    if pair in seen:
                        continue
                    seen.add(pair)
                    findings.append(
                        self._finding(
                            reader, calls, request, change, chunk, candidate, claim, state
                        )
                    )
                if request.verification_mode == VerificationMode.TEMPORAL:
                    fragments = list(
                        islice(removed_fragments(reader, chunk.path), MAX_REMOVED_GROUPS + 1)
                    )
                    if len(fragments) > MAX_REMOVED_GROUPS:
                        state.limited = True
                    head_text = reader.read(comparison.head_sha, chunk.path)
                    if head_text is not None:
                        for fragment in fragments[:MAX_REMOVED_GROUPS]:
                            for claim in self._extract(reader, calls, fragment, None, cache, state):
                                if claim.quotation.content in head_text:
                                    continue
                                extracted.add(claim.claim_id)
                                pair = change.change_id, claim.claim_id
                                if pair in seen:
                                    continue
                                seen.add(pair)
                                findings.append(
                                    self._finding(
                                        reader,
                                        calls,
                                        request,
                                        change,
                                        chunk,
                                        candidate,
                                        claim,
                                        state,
                                        removed=True,
                                    )
                                )
            except HANDLED_FAILURES:
                state.failed += 1
            failed_candidates += int(prior_failures != state.failed)
        warnings = [
            "Missing candidates leave repository-wide consistency undetermined.",
            "Citation validation checks provenance. Semantic assessments require review.",
        ]
        if upstream is None:
            warnings.append(
                "Oracle candidate selection bypassed retrieval. Keep these results separate."
            )
        elif not upstream_complete:
            warnings.extend(upstream.warnings)
        if state.failed:
            warnings.append(
                "One or more claims or candidates failed validation, inference, or a budget."
            )
        if state.skipped:
            warnings.append("Some proposed claims were rejected or exceeded the extraction limit.")
        if state.limited or reader.limited:
            warnings.append(
                "Selection, historical evidence, or analysis duration limits reduced coverage."
            )
        complete = upstream_complete and not (
            state.failed or state.skipped or state.limited or reader.limited
        )
        verified = {
            finding.claim.claim_id
            for finding in findings
            if any(
                item is not None and item.assessed_by == "MODEL"
                for item in (finding.base_verification, finding.head_verification)
            )
        }
        uncertain = sum(
            finding.classification == TemporalState.INSUFFICIENT_EVIDENCE
            or (
                finding.classification is None
                and finding.head_verification is not None
                and finding.head_verification.verification_state
                == VerificationState.INSUFFICIENT_EVIDENCE
            )
            for finding in findings
        )
        return DocumentationImpactReport(
            repository_id=repository_id,
            base_sha=comparison.base_sha,
            head_sha=comparison.head_sha,
            evaluation="END_TO_END" if upstream is not None else "ORACLE_CANDIDATES",
            verification_mode=request.verification_mode,
            query_strategy=request.query_strategy.value if upstream is not None else None,
            query_builder_version=upstream.queries[0].builder_version
            if upstream and upstream.queries
            else None,
            retrieval_mode=request.retrieval_mode.value if upstream is not None else None,
            top_k=request.top_k if upstream is not None else None,
            corpus_id=upstream.corpus_id if upstream is not None else None,
            embedding_model=upstream.model if upstream is not None else None,
            retrieval_summary=upstream.summary if upstream is not None else None,
            retrieval_configuration=request.configuration.model_dump(mode="json"),
            verification=request.verification,
            model=model,
            prompt_version=PROMPT_VERSION,
            prompt_hashes=PROMPT_HASHES,
            runtime_limits={
                "max_candidates": self.settings.max_candidates,
                "max_claims_per_chunk": self.settings.max_claims_per_chunk,
                "max_calls": self.settings.max_calls,
                "max_duration_seconds": self.settings.max_duration_seconds,
                "concurrency": self.settings.concurrency,
            },
            candidates=candidates,
            findings=findings,
            warnings=warnings,
            summary=VerificationSummary(
                retrieved_candidates=len(candidates),
                selected_candidates=min(len(selected), stop),
                extracted_claims=len(extracted),
                verified_claims=len(verified),
                skipped_claims=state.skipped,
                uncertain_findings=uncertain,
                failed_candidates=failed_candidates,
                failed_operations=state.failed,
                model_calls=calls.count,
                input_tokens=calls.inputs if calls.usage_complete else None,
                output_tokens=calls.outputs if calls.usage_complete else None,
                duration_ms=round((perf_counter() - started) * 1000, 3),
                complete=complete,
            ),
        )

    def _extract(
        self,
        reader: PinnedEvidence,
        calls: VerificationCalls,
        evidence: EvidenceReference,
        chunk_id: str | None,
        cache: dict[str, list[DocumentationClaim]],
        state: WorkState,
    ) -> list[DocumentationClaim]:
        key = identity(evidence.evidence_id, chunk_id)
        if key not in cache:
            claims, rejected = calls.extract(reader, evidence, chunk_id)
            cache[key] = claims
            state.skipped += rejected
        return cache[key]

    def _finding(
        self,
        reader: PinnedEvidence,
        calls: VerificationCalls,
        request: VerificationRequest,
        change: StructuredChange,
        chunk: DocumentationChunk,
        candidate: ChangeCandidate | None,
        claim: DocumentationClaim,
        state: WorkState,
        *,
        removed: bool = False,
    ) -> TemporalFinding:
        before: DocumentationClaim | None = None
        base_result: ClaimVerification | None = None
        head_result: ClaimVerification | None = None
        base_bundle: EvidenceBundle | None = None
        head_bundle: EvidenceBundle | None = None
        classification: TemporalState | None = None
        synchronized = False
        lifecycle = ClaimLifecycle.NOT_EVALUATED
        reason = "Head-only assessment does not align historical documentation."
        if request.verification_mode == VerificationMode.TEMPORAL:
            if removed:
                lifecycle, before, reason = (
                    ClaimLifecycle.REMOVED,
                    claim,
                    "The base quotation appears in a pure deletion.",
                )
            else:
                lifecycle, before, reason = align_claim(reader, claim)

        def assess(
            side_claim: DocumentationClaim, base_side: bool
        ) -> tuple[EvidenceBundle, ClaimVerification]:
            evidence = source_bundle(
                reader,
                change,
                side_claim,
                base_side=base_side,
                byte_limit=request.verification.max_evidence_bytes,
            )
            state.limited |= bool(evidence.limitations)
            try:
                return evidence, calls.assess(reader, side_claim, evidence, change)
            except HANDLED_FAILURES:
                state.failed += 1
                return evidence, policy(
                    side_claim,
                    "The assessment failed output validation, inference or a resource budget.",
                )

        if before is not None:
            base_bundle, base_result = assess(before, True)
        if not removed:
            head_bundle, head_result = assess(claim, False)
        if request.verification_mode == VerificationMode.TEMPORAL:
            classification, synchronized = classify(
                lifecycle,
                base_result.verification_state if base_result else None,
                head_result.verification_state if head_result else None,
            )
        return TemporalFinding(
            finding_id=identity(
                PROMPT_VERSION, request.verification_mode, change.change_id, claim.claim_id
            ),
            change_id=change.change_id,
            chunk_id=chunk.chunk_id,
            lifecycle=lifecycle,
            alignment_reason=reason,
            classification=classification,
            synchronized_update=synchronized,
            claim=claim,
            base_claim=before,
            base_verification=base_result,
            head_verification=head_result,
            base_evidence=base_bundle,
            head_evidence=head_bundle,
            candidate=candidate,
            change=change,
        )
