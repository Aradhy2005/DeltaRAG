from collections.abc import Sequence
from hashlib import sha256

import pytest

from app.detection.deterministic_detector import detect
from app.detection.reference_extractor import extract_references, identifier_parts
from app.schemas.documentation import (
    DocumentationChunk,
    DocumentationIngestionRequest,
    DocumentationIngestionResult,
    DocumentationSection,
    IngestionSummary,
)
from app.schemas.impact import (
    BaselineConfiguration,
    BaselineLimits,
    ImpactClassification,
    MatchContext,
    MatchStrategy,
    ReferenceKind,
)
from app.schemas.semantic_changes import (
    AnalysisLimits,
    ChangeCategory,
    DiffAssociation,
    EvidenceAvailability,
    SemanticAnalysisResult,
    SemanticAnalysisSummary,
    SourceEvidence,
    StructuredChange,
    SymbolKind,
    ValueKind,
)

BASE = "a" * 40
HEAD = "b" * 40


def _change(
    name: str,
    *,
    path: str = "src/auth.py",
    category: ChangeCategory = ChangeCategory.FUNCTION_BODY_CHANGED,
    property_name: str = "body",
    key: str | None = None,
) -> StructuredChange:
    leaf = name.rsplit(".", 1)[-1]
    kind = (
        SymbolKind.ASSIGNMENT
        if category == ChangeCategory.CONSTANT_VALUE_CHANGED
        else SymbolKind.FUNCTION
    )
    removed = category == ChangeCategory.FUNCTION_REMOVED
    return StructuredChange(
        change_id=key or name,
        repository_id="demo",
        base_sha=BASE,
        head_sha=HEAD,
        change_type=category,
        symbol_type=kind,
        symbol=leaf,
        qualified_name=name,
        parent_scope=name.rpartition(".")[0] or None,
        property_name=property_name,
        old_value=60,
        new_value=None if removed else 15,
        old_value_kind=ValueKind.LITERAL,
        new_value_kind=ValueKind.ABSENT if removed else ValueKind.LITERAL,
        old_fingerprint="old",
        new_fingerprint=None if removed else "new",
        old_evidence=SourceEvidence(
            commit_sha=BASE,
            path=path,
            start_line=1,
            end_line=1,
            start_byte_column=0,
            end_byte_column=28,
            excerpt=f"{leaf} = 60",
            content_hash="old",
        ),
        new_evidence=None
        if removed
        else SourceEvidence(
            commit_sha=HEAD,
            path=path,
            start_line=1,
            end_line=1,
            start_byte_column=0,
            end_byte_column=28,
            excerpt=f"{leaf} = 15",
            content_hash="new",
        ),
        evidence_availability=EvidenceAvailability.OLD_ONLY
        if removed
        else EvidenceAvailability.BOTH,
        diff_association=DiffAssociation.UNAVAILABLE,
        hunks=[],
        description="Synthetic structure change.",
    )


def _source(changes: Sequence[StructuredChange], complete: bool = True) -> SemanticAnalysisResult:
    count = len(changes)
    return SemanticAnalysisResult(
        repository_id="demo",
        base_sha=BASE,
        head_sha=HEAD,
        limits=AnalysisLimits(),
        summary=SemanticAnalysisSummary(
            changed_source_files=count,
            analyzed_files=count,
            non_structural_files=0,
            partial_files=0,
            skipped_files=0,
            unsupported_files=0,
            source_bytes_read=0,
            extracted_symbols=count,
            changes=count,
            counts_by_type={},
            complete=complete,
        ),
        files=[],
        changes=list(changes),
        warnings=[],
    )


def _evidence(path: str, text: str, start: int, end: int, ordinal: int) -> dict[str, object]:
    source = text[start:end]
    return {
        "repository_id": "demo",
        "commit_sha": HEAD,
        "path": path,
        "heading": None,
        "heading_path": (),
        "start_line": text.count("\n", 0, start) + 1,
        "end_line": text.count("\n", 0, end - 1) + 1,
        "start_offset": start,
        "end_offset": end,
        "source_content": source,
        "content_hash": sha256(source.encode()).hexdigest(),
        "ordinal": ordinal,
    }


def _docs(
    texts: dict[str, str],
    bounds: dict[str, list[tuple[int, int]]] | None = None,
    *,
    complete: bool = True,
) -> DocumentationIngestionResult:
    sections = []
    chunks = []
    for path, text in texts.items():
        sections.append(
            DocumentationSection.model_validate(
                _evidence(path, text, 0, len(text), 1) | {"section_id": path + "#section"},
            )
        )
        for number, (start, end) in enumerate((bounds or {}).get(path, [(0, len(text))]), start=1):
            chunks.append(
                DocumentationChunk.model_validate(
                    _evidence(path, text, start, end, number)
                    | {
                        "chunk_id": f"{path}#{number}",
                        "location_id": f"{path}-{number}",
                        "retrieval_text": "fabricated_token",
                        "continuation": False,
                    }
                )
            )
    return DocumentationIngestionResult(
        repository_id="demo",
        commit_sha=HEAD,
        configuration=DocumentationIngestionRequest(revision=HEAD),
        summary=IngestionSummary(
            discovered_documents=len(texts),
            processed_documents=len(texts),
            skipped_documents=0,
            sections=len(sections),
            chunks=len(chunks),
            source_bytes_read=0,
            skip_counts={},
            complete=complete,
        ),
        sections=sections,
        chunks=chunks,
        skipped=[],
    )


def test_mechanical_reference_extraction() -> None:
    changes = [
        _change("TOKEN_EXPIRY_MINUTES"),
        _change("requestTimeoutMillis"),
        _change("Auth.login", property_name="parameters.timeout.default"),
        _change("run"),
        _change("id"),
        _change("ignored", category=ChangeCategory.DOCSTRING_CHANGED),
    ]
    refs = extract_references(changes)
    assert identifier_parts("readHTTPTimeout") == ("read", "http", "timeout")
    assert identifier_parts("TOKEN_EXPIRY_MINUTES") == ("token", "expiry", "minutes")
    assert any(ref.text == "token expiry minutes" for ref in refs["TOKEN_EXPIRY_MINUTES"])
    assert any(ref.text == "request timeout millis" for ref in refs["requestTimeoutMillis"])
    assert any(
        ref.kind == ReferenceKind.PARAMETER and ref.text == "timeout" for ref in refs["Auth.login"]
    )
    assert [ref.kind for ref in refs["run"]] == [ReferenceKind.RELATIVE_PATH]
    assert [ref.kind for ref in refs["id"]] == [ReferenceKind.RELATIVE_PATH]
    assert extract_references(changes)["ignored"] == []


def test_boundaries_case_and_relative_paths() -> None:
    result = detect(
        _source([_change("login")]),
        _docs(
            {
                "wrong.md": (
                    "login_required, prelogin, login2, Widget.login, "
                    "other/src/auth.py, /src/auth.py\n"
                ),
                "ok.md": "Use LOGIN or login. File src/auth.py.\r\n",
                "absolute.md": "https://example.invalid/src/auth.py or src/auth.py.bak\n",
            }
        ),
        BaselineConfiguration(),
    )
    [candidate] = result.candidates
    assert candidate.documentation.path == "ok.md" and candidate.rank == 50
    strategies = {m.evidence.text: m.strategy for m in candidate.matched_references}
    assert strategies == {
        "LOGIN": MatchStrategy.IDENTIFIER_CASEFOLD,
        "login": MatchStrategy.IDENTIFIER_EXACT,
        "src/auth.py": MatchStrategy.PATH_EXACT,
    }
    for match in candidate.matched_references:
        assert (
            candidate.documentation.source_content[
                match.evidence.start_offset : match.evidence.end_offset
            ]
            == match.evidence.text
        )


def test_qualified_scopes_and_parameter_context_gate() -> None:
    result = detect(
        _source(
            [
                _change("AuthService.login", property_name="parameters.timeout.default"),
                _change("AdminService.login"),
            ]
        ),
        _docs(
            {
                "bare.md": "login timeout\n",
                "auth.md": (
                    "timeout by itself\nUse \x60AUTHservice.login\x60 with \x60timeout\x60.\n"
                ),
                "admin.md": "Use AdminService.login here.\n",
            }
        ),
        BaselineConfiguration(),
    )
    assert [(c.qualified_symbol, c.documentation.path) for c in result.candidates] == [
        ("AdminService.login", "admin.md"),
        ("AuthService.login", "auth.md"),
    ]
    auth = result.candidates[1]
    assert auth.matched_references[0].strategy == MatchStrategy.QUALIFIED_CASEFOLD
    assert auth.matched_references[0].context == MatchContext.INLINE_CODE
    [param] = [
        m for m in auth.matched_references if m.strategy == MatchStrategy.CONTEXTUAL_PARAMETER
    ]
    assert param.evidence.start_line == 2
    assert (
        param.supporting_evidence is not None
        and param.supporting_evidence.text == "AUTHservice.login"
    )


def test_normalized_sequences_preserve_raw_text_and_never_use_numbers_as_references() -> None:
    result = detect(
        _source(
            [
                _change("TOKEN_EXPIRY_MINUTES"),
                _change("requestTimeoutMillis"),
                _change("fabricated_token"),
            ]
        ),
        _docs(
            {
                "token.md": "Set token  expiry minutes.\nUsed token_expiry_minutes_extra before.\n",
                "request.md": "Set request_timeout_millis.\n",
                "numeric.md": "60 or 15\n",
            }
        ),
        BaselineConfiguration(),
    )
    assert [(c.qualified_symbol, c.documentation.path) for c in result.candidates] == [
        ("requestTimeoutMillis", "request.md"),
        ("TOKEN_EXPIRY_MINUTES", "token.md"),
    ]
    assert result.candidates[1].matched_references[0].evidence.text == "token  expiry minutes"
    assert all(c.rank == 20 for c in result.candidates)
    assert [item.qualified_symbol for item in result.unmatched] == ["fabricated_token"]


def test_overlap_and_many_to_many_dedup_are_stable() -> None:
    text = "Beginning. See \x60refresh_session\x60 and \x60rotate_session\x60. End.\n"
    docs = _docs(
        {"both.md": text, "other.md": "refresh_session\n"},
        {"both.md": [(0, len(text) - 4), (9, len(text))]},
    )
    changes = _source([_change("refresh_session"), _change("rotate_session")])
    config = BaselineConfiguration()
    first = detect(changes, docs, config)
    second = detect(changes, docs, config)
    assert first.candidates == second.candidates
    assert first.summary.unique_affected_documents == 2 and first.summary.candidates == 3
    assert len({item.candidate_id for item in first.candidates}) == 3
    shared = [item for item in first.candidates if item.documentation.path == "both.md"]
    assert len(shared) == 2
    assert all(
        item.chunk_id == "both.md#1" and item.overlapping_chunk_ids == ["both.md#2"]
        for item in shared
    )
    assert all(len(item.matched_references) == 1 for item in shared)


def test_fenced_literal_rules_and_conflicting_head_values() -> None:
    change = _change("TOKEN_EXPIRY_MINUTES", category=ChangeCategory.CONSTANT_VALUE_CHANGED)
    result = detect(
        _source([change]),
        _docs(
            {
                "stale.md": "\x60\x60\x60python\nTOKEN_EXPIRY_MINUTES = 60\n\x60\x60\x60\n",
                "updated.md": "TOKEN_EXPIRY_MINUTES defaults to 15.\n",
                "conflict.md": (
                    "TOKEN_EXPIRY_MINUTES defaults to 60.\nTOKEN_EXPIRY_MINUTES defaults to 15.\n"
                ),
                "negative.md": "TOKEN_EXPIRY_MINUTES does not default to 60.\n",
            }
        ),
        BaselineConfiguration(),
    )
    assert result.summary.candidates == 4
    [finding] = result.findings
    assert finding.classification == ImpactClassification.POTENTIAL_OUTDATED_LITERAL
    assert finding.documentation.path == "stale.md" and finding.documentation.start_line == 2
    assert finding.documentation.text == "TOKEN_EXPIRY_MINUTES = 60"
    assert finding.matched_reference.context == MatchContext.FENCED_CODE
    assert finding.old_source is not None and finding.old_source.commit_sha == BASE
    assert finding.new_source is not None and finding.new_source.commit_sha == HEAD


def test_removed_reference_requires_an_explicit_reference_and_old_evidence() -> None:
    result = detect(
        _source([_change("refresh_session", category=ChangeCategory.FUNCTION_REMOVED)]),
        _docs(
            {
                "prose.md": "Please refresh_session when necessary.\n",
                "code.md": "Use \x60refresh_session\x60.\n",
            }
        ),
        BaselineConfiguration(),
    )
    assert result.summary.candidates == 2
    [finding] = result.findings
    assert finding.classification == ImpactClassification.POTENTIAL_OUTDATED_REFERENCE
    assert finding.documentation.path == "code.md" and finding.new_source is None


@pytest.mark.parametrize("partial", ["source", "docs", "postings", "references", "candidates"])
def test_partial_processing_is_not_a_complete_negative(partial: str) -> None:
    changes = _source(
        [_change("refresh_session"), _change("rotate_session")], complete=partial != "source"
    )
    docs = _docs(
        {"one.md": "refresh_session\nrefresh_session\n", "two.md": "refresh_session\n"},
        complete=partial != "docs",
    )
    limits = {
        "postings": BaselineLimits(max_comparisons=1),
        "references": BaselineLimits(max_references=1),
        "candidates": BaselineLimits(max_candidates_per_change=1),
    }.get(partial, BaselineLimits())
    result = detect(changes, docs, BaselineConfiguration(limits=limits))
    assert not result.summary.complete
    assert result.summary.source_complete == (partial != "source")
    assert result.summary.documentation_complete == (partial != "docs")
    assert result.summary.matching_complete == (partial in {"source", "docs"})
    assert result.unmatched
    assert all(
        u.classification == ImpactClassification.INSUFFICIENT_EVIDENCE for u in result.unmatched
    )


def test_findings_budget_does_not_turn_a_complete_search_into_a_false_negative() -> None:
    source = _source(
        [
            _change("refresh_session", category=ChangeCategory.FUNCTION_REMOVED),
            _change("rotate_session"),
        ]
    )
    docs = _docs({"one.md": "\x60refresh_session\x60\n", "two.md": "\x60refresh_session\x60\n"})
    result = detect(source, docs, BaselineConfiguration(limits=BaselineLimits(max_findings=1)))
    assert (
        result.summary.matching_complete
        and not result.summary.rules_complete
        and not result.summary.complete
    )
    assert result.summary.candidates == 2 and result.summary.findings == 1
    assert result.unmatched[0].classification == ImpactClassification.NO_MATCH


def test_optional_rules_do_not_change_reference_ranking_or_ids() -> None:
    source = _source([_change("refresh_session", category=ChangeCategory.FUNCTION_REMOVED)])
    docs = _docs({"one.md": "\x60refresh_session\x60\n"})
    with_rules = detect(source, docs, BaselineConfiguration())
    without_rules = detect(source, docs, BaselineConfiguration(evaluate_rules=False))
    assert with_rules.findings and not without_rules.findings
    assert with_rules.candidates == without_rules.candidates
    assert without_rules.summary.complete


def test_forged_or_wrong_revision_documentation_is_rejected() -> None:
    source = _source([_change("refresh_session")])
    docs = _docs({"one.md": "refresh_session\n"})
    with pytest.raises(ValueError, match="pinned head"):
        detect(source, docs.model_copy(update={"commit_sha": BASE}), BaselineConfiguration())
    docs.chunks[0].source_content = "fabricated\n"
    with pytest.raises(ValueError, match="outside the pinned source"):
        detect(source, docs, BaselineConfiguration())
