import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from app.detection.reference_matcher import CODE_CONTEXTS, DocumentText
from app.schemas.impact import (
    DocumentationExcerpt,
    FindingClassification,
    ImpactCandidate,
    ImpactClassification,
    MatchStrategy,
    ReferenceMatch,
)
from app.schemas.semantic_changes import ChangeCategory, StructuredChange, ValueKind

ASSERTION = re.compile(
    r"(?P<qid>\x60?)(?P<name>[^\W\d]\w*(?:\.[^\W\d]\w*)*)(?P=qid)"
    r"[ \t]*(?P<operator>defaults[ \t]+to|=)[ \t]*"
    r"(?P<qval>\x60?)(?P<value>[+-]?[0-9]{1,20})(?P=qval)\.?"
)
EXACT_SYMBOL = frozenset({MatchStrategy.IDENTIFIER_EXACT, MatchStrategy.QUALIFIED_EXACT})
REMOVED_SYMBOL = frozenset({ChangeCategory.FUNCTION_REMOVED, ChangeCategory.CLASS_REMOVED})


@dataclass(frozen=True)
class LiteralAssertion:
    value: int
    assignment_form: bool
    evidence: DocumentationExcerpt


@dataclass(frozen=True)
class RuleObservation:
    rule: str
    classification: FindingClassification
    match: ReferenceMatch
    evidence: DocumentationExcerpt
    explanation: str


def _assertions(doc: DocumentText, sha: str) -> dict[str, list[LiteralAssertion]]:
    assertions: dict[str, list[LiteralAssertion]] = {}
    for index, raw_line in enumerate(doc.lines):
        line = raw_line.rstrip("\r\n")
        assertion = line.strip(" \t")
        if assertion.startswith(("- ", "* ", "+ ")):
            assertion = assertion[2:].lstrip(" \t")
        if (
            assertion.startswith("\x60")
            and assertion.endswith("\x60")
            and assertion.count("\x60") == 2
        ):
            assertion = assertion[1:-1]
        match = ASSERTION.fullmatch(assertion)
        if match is None:
            continue
        evidence = DocumentationExcerpt(
            commit_sha=sha,
            path=doc.path,
            start_line=index + 1,
            end_line=index + 1,
            start_offset=doc.offsets[index],
            end_offset=doc.offsets[index] + len(line),
            text=line,
        )
        assertions.setdefault(match["name"], []).append(
            LiteralAssertion(
                int(match["value"]),
                match["operator"] == "=",
                evidence,
            )
        )
    return assertions


def observations(
    candidates: Sequence[ImpactCandidate],
    changes: dict[str, StructuredChange],
    documents: dict[str, DocumentText],
) -> Iterator[tuple[ImpactCandidate, RuleObservation]]:
    assertion_cache: dict[str, dict[str, list[LiteralAssertion]]] = {}
    seen: set[tuple[str, str, str]] = set()

    for candidate in candidates:
        change = changes[candidate.change_id]
        path = candidate.documentation.path
        if change.old_evidence is None or change.old_evidence.excerpt is None:
            continue
        exact = [match for match in candidate.matched_references if match.strategy in EXACT_SYMBOL]
        if not exact:
            continue
        if change.change_type in REMOVED_SYMBOL:
            selected = next(
                (
                    match
                    for match in exact
                    if (
                        match.context in CODE_CONTEXTS
                        or match.strategy == MatchStrategy.QUALIFIED_EXACT
                    )
                ),
                None,
            )
            key = (change.change_id, path, "REMOVED_SYMBOL_V1")
            if selected is not None and key not in seen:
                seen.add(key)
                yield (
                    candidate,
                    RuleObservation(
                        key[-1],
                        ImpactClassification.POTENTIAL_OUTDATED_REFERENCE,
                        selected,
                        selected.evidence,
                        "Head documentation explicitly references a removed definition. "
                        "Another definition or re-export may still provide the symbol.",
                    ),
                )
        if (
            change.change_type != ChangeCategory.CONSTANT_VALUE_CHANGED
            or change.old_value_kind != ValueKind.LITERAL
            or change.new_value_kind != ValueKind.LITERAL
            or type(change.old_value) is not int
            or type(change.new_value) is not int
            or change.new_evidence is None
            or change.new_evidence.excerpt is None
        ):
            continue
        key = (change.change_id, path, "EXPLICIT_INTEGER_V1")
        if key in seen:
            continue
        if path not in assertion_cache:
            assertion_cache[path] = _assertions(documents[path], candidate.head_sha)
        assertions = assertion_cache[path]
        for match in exact:
            if match.reference.requires_path_context:
                continue
            names = {change.qualified_name}
            if change.parent_scope is None:
                names.add(change.symbol)
            named = [item for name in sorted(names) for item in assertions.get(name, ())]
            if not named or any(item.value != change.old_value for item in named):
                continue
            literal = next(
                (
                    item
                    for item in assertions.get(match.evidence.text, ())
                    if (
                        item.evidence.start_line == match.evidence.start_line
                        and (not item.assignment_form or match.context in CODE_CONTEXTS)
                        and candidate.documentation.start_offset <= item.evidence.start_offset
                        and item.evidence.end_offset <= candidate.documentation.end_offset
                    )
                ),
                None,
            )
            if literal is None:
                continue
            seen.add(key)
            yield (
                candidate,
                RuleObservation(
                    key[-1],
                    ImpactClassification.POTENTIAL_OUTDATED_LITERAL,
                    match,
                    literal.evidence,
                    "A supported statement in the head document names the changed constant and "
                    "states its previous integer value.",
                ),
            )
            break
