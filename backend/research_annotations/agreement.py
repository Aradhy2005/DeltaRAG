from collections import Counter
from collections.abc import Sequence
from typing import Literal

from app.schemas.requirements import Applicability
from research_annotations.schema import Alignment, Packet, Record, Reference, Unit


class CategoricalAgreement(Record):
    pairs: int
    matches: int
    raw: float | None
    kappa: float | None
    undefined: Literal["NO_PAIRED_UNITS", "CHANCE_AGREEMENT_ONE"] | None
    left_labels: dict[str, int]
    right_labels: dict[str, int]


def categorical(pairs: Sequence[tuple[str, str]]) -> CategoricalAgreement:
    count = len(pairs)
    left = Counter(a for a, _ in pairs)
    right = Counter(b for _, b in pairs)
    matches = sum(a == b for a, b in pairs)
    labels = sorted(left.keys() | right.keys())
    expected = sum(left[label] * right[label] for label in labels)
    denominator = count * count - expected
    reason: Literal["NO_PAIRED_UNITS", "CHANCE_AGREEMENT_ONE"] | None = None
    if not count:
        reason = "NO_PAIRED_UNITS"
    elif not denominator:
        reason = "CHANCE_AGREEMENT_ONE"
    return CategoricalAgreement(
        pairs=count,
        matches=matches,
        raw=matches / count if count else None,
        kappa=(matches * count - expected) / denominator if denominator else None,
        undefined=reason,
        left_labels={label: left[label] for label in labels},
        right_labels={label: right[label] for label in labels},
    )


class Disagreement(Record):
    left_key: str
    right_key: str
    fields: tuple[str, ...]


class Comparison(Record):
    unit: Unit
    left_reviewer: str
    right_reviewer: str
    matched: int
    same_key_matches: int
    renamed_key_matches: int
    left_only: tuple[str, ...]
    right_only: tuple[str, ...]
    discovery_jaccard: float | None
    applicability: CategoricalAgreement
    expected_fact_pairs: int
    expected_fact_matches: int
    expected_fact_raw: float | None
    disagreements: tuple[Disagreement, ...]


def _check_pair(left: Packet, right: Packet, alignment: Alignment) -> None:
    if not left.complete or not right.complete:
        raise ValueError("Comparison requires two completed packets")
    if left.reviewer_id == right.reviewer_id:
        raise ValueError("Comparison requires two distinct reviewers")
    if left.unit != right.unit or left.unit != alignment.unit:
        raise ValueError("Comparison requires the same revision, policy, protocol and origin")
    if (left.reviewer_id, right.reviewer_id) != (
        alignment.left_reviewer,
        alignment.right_reviewer,
    ):
        raise ValueError("Alignment reviewers must match packet order")


def compare(left: Packet, right: Packet, alignment: Alignment) -> Comparison:
    _check_pair(left, right, alignment)
    left_refs = {ref.semantic_key: ref for ref in left.references}
    right_refs = {ref.semantic_key: ref for ref in right.references}
    left_matched = {m.left_key for m in alignment.matches}
    right_matched = {m.right_key for m in alignment.matches}
    if left_matched - left_refs.keys() or right_matched - right_refs.keys():
        raise ValueError("An alignment key is missing from its reviewer packet")

    pairs = [
        (left_refs[m.left_key], right_refs[m.right_key])
        for m in sorted(alignment.matches, key=lambda match: (match.left_key, match.right_key))
    ]
    disagreements: list[Disagreement] = []
    fact_pairs = fact_matches = 0
    for a, b in pairs:
        fields = differing_labels(a, b)
        if _comparable_facts(a, b):
            fact_pairs += 1
            fact_matches += "expected_facts" not in fields
        if fields:
            disagreements.append(
                Disagreement(left_key=a.semantic_key, right_key=b.semantic_key, fields=fields)
            )

    matched = len(pairs)
    union = len(left_refs) + len(right_refs) - matched
    same_key = sum(a.semantic_key == b.semantic_key for a, b in pairs)
    return Comparison(
        unit=left.unit,
        left_reviewer=left.reviewer_id,
        right_reviewer=right.reviewer_id,
        matched=matched,
        same_key_matches=same_key,
        renamed_key_matches=matched - same_key,
        left_only=tuple(sorted(left_refs.keys() - left_matched)),
        right_only=tuple(sorted(right_refs.keys() - right_matched)),
        discovery_jaccard=matched / union if union else None,
        applicability=categorical([(a.applicability, b.applicability) for a, b in pairs]),
        expected_fact_pairs=fact_pairs,
        expected_fact_matches=fact_matches,
        expected_fact_raw=fact_matches / fact_pairs if fact_pairs else None,
        disagreements=tuple(disagreements),
    )


def _comparable_facts(a: Reference, b: Reference) -> bool:
    return (
        a.category == b.category and a.applicability == b.applicability == Applicability.APPLICABLE
    )


def differing_labels(a: Reference, b: Reference) -> tuple[str, ...]:
    fields = [
        label
        for label in ("category", "applicability", "priority")
        if getattr(a, label) != getattr(b, label)
    ]
    if _comparable_facts(a, b) and set(a.expected_facts) != set(b.expected_facts):
        fields.append("expected_facts")
    return tuple(fields)
