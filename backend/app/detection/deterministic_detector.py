from dataclasses import dataclass, field
from hashlib import sha256
from itertools import islice
from json import dumps
from time import perf_counter

from app.detection.deterministic_rules import observations
from app.detection.reference_extractor import IGNORED_CHANGES, extract_references
from app.detection.reference_matcher import (
    CODE_CONTEXTS,
    RANKS,
    Occurrence,
    ReferenceIndex,
    build_index,
    match_strategy,
    reference_key,
)
from app.schemas.documentation import DocumentationChunk, DocumentationIngestionResult
from app.schemas.documentation import SourceEvidence as DocumentationEvidence
from app.schemas.impact import (
    BaselineConfiguration,
    BaselineResult,
    BaselineSummary,
    CodeReference,
    DeterministicFinding,
    ImpactCandidate,
    ImpactClassification,
    ReferenceKind,
    ReferenceMatch,
    UnmatchedChange,
    UnmatchedClassification,
)
from app.schemas.semantic_changes import SemanticAnalysisResult, StructuredChange

MAX_MATCHES_PER_CANDIDATE = 12


def _identity(*parts: str) -> str:
    return sha256(dumps(("B0", "1.0.0", *parts), separators=(",", ":")).encode()).hexdigest()


@dataclass
class CandidateDraft:
    change: StructuredChange
    chunk: DocumentationChunk
    overlaps: set[str] = field(default_factory=set)
    matches: list[ReferenceMatch] = field(default_factory=list)

    @property
    def order(self) -> tuple[int, bool, str, int, str]:
        best = self.matches[0]
        return (
            -RANKS[best.strategy],
            best.context not in CODE_CONTEXTS,
            self.chunk.path,
            self.chunk.start_offset,
            self.change.change_id,
        )


@dataclass
class MatchingBudget:
    comparisons: int = 0
    complete: bool = True


def _collect_hits(
    index: ReferenceIndex,
    refs: list[CodeReference],
    budget: MatchingBudget,
    comparison_limit: int,
) -> list[tuple[CodeReference, Occurrence, Occurrence | None]]:
    path_hits: dict[tuple[str, int], Occurrence] = {}
    symbol_hits: dict[tuple[str, int], Occurrence] = {}
    pending: list[tuple[CodeReference, Occurrence]] = []
    output = []
    # Establish path witnesses before scoped symbols and identifiers before parameters.
    for ref in sorted(refs, key=lambda ref: ref.kind != ReferenceKind.RELATIVE_PATH):
        for hit in index.postings.get(reference_key(ref), ()):
            if budget.comparisons >= comparison_limit:
                budget.complete = False
                break
            budget.comparisons += 1
            key = hit.path, hit.line
            if ref.kind == ReferenceKind.PARAMETER:
                pending.append((ref, hit))
                continue
            support = path_hits.get(key) if ref.requires_path_context else None
            if ref.requires_path_context and support is None:
                continue
            if ref.kind == ReferenceKind.RELATIVE_PATH:
                path_hits.setdefault(key, hit)
            elif ref.kind in {ReferenceKind.QUALIFIED_SYMBOL, ReferenceKind.SYMBOL}:
                symbol_hits.setdefault(key, hit)
            output.append((ref, hit, support))
    for ref, hit in pending:
        symbol = symbol_hits.get((hit.path, hit.line))
        if symbol is not None and symbol.end <= hit.start:
            output.append((ref, hit, symbol))
    return output


def _match_key(item: ReferenceMatch) -> tuple[int, bool, int, int, str]:
    return (
        -RANKS[item.strategy],
        item.context not in CODE_CONTEXTS,
        item.evidence.start_offset,
        item.evidence.end_offset,
        item.reference.text,
    )


def _drafts(
    index: ReferenceIndex,
    change: StructuredChange,
    hits: list[tuple[CodeReference, Occurrence, Occurrence | None]],
    budget: MatchingBudget,
) -> list[CandidateDraft]:
    best: dict[tuple[str, int, int], tuple[ReferenceMatch, list[DocumentationChunk]]] = {}
    for reference, hit, support in hits:
        document = index.documents[hit.path]
        start = min(hit.start, support.start) if support is not None else hit.start
        end = max(hit.end, support.end) if support is not None else hit.end
        window = Occurrence(hit.path, hit.line, start, end, "", hit.context)
        containing = document.containing_chunks(window)
        if not containing:
            budget.complete = False
            continue
        match = ReferenceMatch(
            reference=reference,
            strategy=match_strategy(reference, hit),
            context=hit.context,
            evidence=hit.evidence(change.head_sha),
            supporting_evidence=support.evidence(change.head_sha) if support is not None else None,
        )
        key = hit.path, hit.start, hit.end
        if key not in best or _match_key(match) < _match_key(best[key][0]):
            best[key] = match, containing

    drafts: dict[str, CandidateDraft] = {}
    for match, containing in best.values():
        first, *overlaps = containing
        draft = drafts.setdefault(first.chunk_id, CandidateDraft(change, first))
        draft.matches.append(match)
        draft.overlaps.update(item.chunk_id for item in overlaps)
    for draft in drafts.values():
        draft.matches.sort(key=_match_key)
        if len(draft.matches) > MAX_MATCHES_PER_CANDIDATE:
            budget.complete = False
            del draft.matches[MAX_MATCHES_PER_CANDIDATE:]
    return sorted(drafts.values(), key=lambda draft: draft.order)


def _candidate(draft: CandidateDraft) -> ImpactCandidate:
    change, chunk = draft.change, draft.chunk
    best = draft.matches[0]
    label = best.strategy.value.lower().replace("_", " ")
    return ImpactCandidate(
        candidate_id=_identity(
            change.repository_id, change.base_sha, change.head_sha, change.change_id, chunk.chunk_id
        ),
        repository_id=change.repository_id,
        base_sha=change.base_sha,
        head_sha=change.head_sha,
        change_id=change.change_id,
        change_category=change.change_type,
        qualified_symbol=change.qualified_name,
        chunk_id=chunk.chunk_id,
        overlapping_chunk_ids=sorted(draft.overlaps),
        documentation=DocumentationEvidence.model_validate(chunk, from_attributes=True),
        old_source=change.old_evidence,
        new_source=change.new_evidence,
        source_limitations=change.limitations,
        matched_references=draft.matches,
        rank=RANKS[best.strategy],
        explanation=f"Head documentation contains a supported {label} reference.",
    )


def detect(
    source: SemanticAnalysisResult,
    docs: DocumentationIngestionResult,
    config: BaselineConfiguration,
) -> BaselineResult:
    started = perf_counter()
    if source.repository_id != docs.repository_id or source.head_sha != docs.commit_sha:
        raise ValueError("Baseline inputs must share one repository and pinned head commit")
    if any(
        (item.repository_id, item.base_sha, item.head_sha)
        != (source.repository_id, source.base_sha, source.head_sha)
        or any(
            evidence is not None and evidence.commit_sha != commit
            for evidence, commit in (
                (item.old_evidence, source.base_sha),
                (item.new_evidence, source.head_sha),
            )
        )
        for item in source.changes
    ):
        raise ValueError("A structured change is outside the pinned comparison")

    limits = config.limits
    changes = {change.change_id: change for change in source.changes}
    refs = extract_references(source.changes)
    selected_refs = {}
    remaining = limits.max_references
    budget = MatchingBudget()
    for change_id, items in refs.items():
        selected = items[:remaining]
        selected_refs[change_id] = selected
        remaining -= len(selected)
        if len(selected) < len(items):
            budget.complete = False

    index = build_index(
        docs, (ref for items in selected_refs.values() for ref in items), limits.max_comparisons
    )
    budget.complete = budget.complete and index.complete
    drafts = []
    for change in source.changes:
        hits = _collect_hits(index, selected_refs[change.change_id], budget, limits.max_comparisons)
        available = _drafts(index, change, hits, budget)
        if len(available) > limits.max_candidates_per_change:
            budget.complete = False
        drafts.extend(available[: limits.max_candidates_per_change])
    drafts.sort(key=lambda item: item.order)
    if len(drafts) > limits.max_candidates:
        budget.complete = False
    candidates = [_candidate(draft) for draft in drafts[: limits.max_candidates]]

    found = (
        list(islice(observations(candidates, changes, index.documents), limits.max_findings + 1))
        if config.evaluate_rules
        else []
    )
    rules_complete = len(found) <= limits.max_findings
    findings = [
        DeterministicFinding(
            finding_id=_identity(
                candidate.change_id, candidate.documentation.path, observation.rule
            ),
            classification=observation.classification,
            rule=observation.rule,
            repository_id=source.repository_id,
            base_sha=source.base_sha,
            head_sha=source.head_sha,
            change_id=candidate.change_id,
            qualified_symbol=candidate.qualified_symbol,
            candidate_id=candidate.candidate_id,
            chunk_id=candidate.chunk_id,
            documentation=observation.evidence,
            matched_reference=observation.match,
            old_source=candidate.old_source,
            new_source=candidate.new_source,
            explanation=observation.explanation,
        )
        for candidate, observation in found[: limits.max_findings]
    ]

    matched = {candidate.change_id for candidate in candidates}
    search_complete = source.summary.complete and docs.summary.complete and budget.complete
    warnings = [
        "Reference matches and rule findings are potential impacts. "
        "Runtime behavior and contradictions are unverified."
    ]
    if not source.summary.complete:
        warnings.append("Upstream structural analysis was incomplete.")
    if not docs.summary.complete:
        warnings.append("Upstream head documentation ingestion was incomplete.")
    if not budget.complete:
        warnings.append(
            "Candidate processing was incomplete due to a limit "
            "or a reference that crossed chunk boundaries."
        )
    if not rules_complete:
        warnings.append("The deterministic finding limit was reached.")

    unmatched = []
    for change in source.changes:
        if change.change_id in matched:
            continue
        classification: UnmatchedClassification = ImpactClassification.INSUFFICIENT_EVIDENCE
        if change.change_type in IGNORED_CHANGES:
            reason = "Docstring-only and unclassified structural records are outside B0 matching."
        elif not refs[change.change_id]:
            reason = "The change supplied no eligible identifier or source path."
        elif not search_complete:
            reason = "Analysis was incomplete. A supported reference might have been omitted."
        else:
            classification = ImpactClassification.NO_MATCH
            reason = "No supported reference occurred in the ingested head documentation."
        unmatched.append(
            UnmatchedChange(
                change_id=change.change_id,
                change_category=change.change_type,
                qualified_symbol=change.qualified_name,
                classification=classification,
                reason=reason,
            )
        )

    return BaselineResult(
        repository_id=source.repository_id,
        base_sha=source.base_sha,
        head_sha=source.head_sha,
        configuration=config,
        candidates=candidates,
        findings=findings,
        unmatched=unmatched,
        warnings=warnings,
        summary=BaselineSummary(
            structured_changes=len(source.changes),
            ingested_documents=docs.summary.processed_documents,
            ingested_chunks=len(docs.chunks),
            matched_changes=len(matched),
            unmatched_changes=len(unmatched),
            unique_affected_documents=len(
                {candidate.documentation.path for candidate in candidates}
            ),
            candidates=len(candidates),
            findings=len(findings),
            references=limits.max_references - remaining,
            comparisons=budget.comparisons,
            duration_ms=round((perf_counter() - started) * 1000, 3),
            source_complete=source.summary.complete,
            documentation_complete=docs.summary.complete,
            matching_complete=budget.complete,
            rules_complete=rules_complete,
            complete=search_complete and rules_complete,
        ),
    )
