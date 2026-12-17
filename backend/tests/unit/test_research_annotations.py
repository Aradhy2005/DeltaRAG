import json

import pytest
from pydantic import ValidationError

from app.schemas.requirements import Applicability, Category
from research_annotations.agreement import categorical, compare
from research_annotations.schema import (
    Alignment,
    Confidence,
    Evidence,
    Match,
    Origin,
    Packet,
    Priority,
    Reference,
    Unit,
)

UNIT = Unit(repository_id="repo-001", commit_sha="a" * 40, origin=Origin.SYNTHETIC)
CITE = Evidence(path="pyproject.toml", start_line=3, end_line=3)


def reference(key: str, value: str = ">=3.10") -> Reference:
    return Reference(
        semantic_key=key,
        category=Category.RUNTIME,
        required_information="Declared Python version",
        expected_facts=(value,),
        applicability=Applicability.APPLICABLE,
        priority=Priority.MANDATORY,
        evidence=(CITE,),
        confidence=Confidence.HIGH,
        reason="The version is explicitly declared",
    )


def packets() -> tuple[Packet, Packet, Alignment]:
    left = Packet(
        unit=UNIT,
        reviewer_id="reviewer-001",
        complete=True,
        references=(reference("python"), reference("left-unmatched")),
    )
    right = Packet(
        unit=UNIT,
        reviewer_id="reviewer-002",
        complete=True,
        references=(reference("right-unmatched"), reference("compatibility", ">=3.12")),
    )
    alignment = Alignment(
        unit=UNIT,
        left_reviewer=left.reviewer_id,
        right_reviewer=right.reviewer_id,
        decision="SCRIPTED_FIXTURE",
        matches=(Match(left_key="python", right_key="compatibility"),),
    )
    return left, right, alignment


@pytest.mark.parametrize(
    "path", ["../project.toml", "C:/local/project.toml", "x\\y", ".env", "x/.git/config"]
)
def test_invalid_evidence_paths_are_rejected(path: str) -> None:
    with pytest.raises(ValidationError, match="path"):
        Evidence(path=path, start_line=1, end_line=1)


def test_reversed_or_excessive_evidence_range_is_rejected() -> None:
    for start, end in ((3, 2), (1, 101)):
        with pytest.raises(ValidationError, match="line range"):
            Evidence(path="pyproject.toml", start_line=start, end_line=end)


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"evidence": []}, "pinned evidence"),
        ({"expected_facts": []}, "expected facts"),
        ({"evidence": [CITE.model_dump()] * 2}, "Duplicate evidence"),
        ({"expected_facts": [">=3.10"] * 2}, "Duplicate expected facts"),
        ({"applicability": "UNKNOWN"}, "settled expected facts"),
        (
            {"applicability": "NOT_APPLICABLE", "expected_facts": [], "evidence": []},
            "complete scope",
        ),
        ({"reason": "  "}, "at least 1 character"),
    ],
)
def test_reference_rejects_missing_or_inconsistent_support(
    updates: dict[str, object],
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=message):
        Reference.model_validate(reference("python").model_dump() | updates)


def test_packet_enforces_required_fields_and_unique_anonymous_units() -> None:
    left, _, _ = packets()
    data = left.model_dump(mode="json")
    del data["reviewer_id"]
    with pytest.raises(ValidationError, match="reviewer_id"):
        Packet.model_validate(data)
    with pytest.raises(ValidationError, match="reviewer_id"):
        Packet.model_validate_json(json.dumps(data | {"reviewer_id": "real-name"}))
    with pytest.raises(ValidationError, match="Duplicate semantic key"):
        Packet.model_validate(left.model_dump() | {"references": [left.references[0]] * 2})
    with pytest.raises(ValidationError, match="policy_version"):
        Unit.model_validate(UNIT.model_dump() | {"policy_version": "0.2.0"})


def test_alignment_requires_separate_reviewers_and_a_bijection() -> None:
    left, _, alignment = packets()
    with pytest.raises(ValidationError, match="distinct reviewers"):
        Alignment.model_validate(alignment.model_dump() | {"right_reviewer": left.reviewer_id})
    with pytest.raises(ValidationError, match="one-to-one"):
        Alignment.model_validate(alignment.model_dump() | {"matches": alignment.matches * 2})
    with pytest.raises(ValidationError, match="origin"):
        Alignment.model_validate(alignment.model_dump() | {"decision": "HUMAN_REVIEWED"})


def test_discovery_and_value_disagreement_use_explicit_alignment() -> None:
    left, right, alignment = packets()
    report = compare(left, right, alignment)
    assert report.discovery_jaccard == pytest.approx(1 / 3)
    assert report.same_key_matches == 0 and report.renamed_key_matches == 1
    assert report.left_only == ("left-unmatched",) and report.right_only == ("right-unmatched",)
    assert report.applicability.raw == 1.0
    assert report.expected_fact_pairs == 1 and report.expected_fact_matches == 0
    assert report.disagreements[0].fields == ("expected_facts",)
    identical_spelling = right.model_copy(update={"references": left.references})
    no_alignment = alignment.model_copy(update={"matches": ()})
    empty = compare(left, identical_spelling, no_alignment)
    assert empty.matched == 0 and empty.expected_fact_raw is None
    assert empty.applicability.undefined == "NO_PAIRED_UNITS"


def test_comparison_rejects_draft_wrong_scope_and_unknown_links() -> None:
    left, right, alignment = packets()
    with pytest.raises(ValueError, match="completed"):
        compare(left.model_copy(update={"complete": False}), right, alignment)
    with pytest.raises(ValueError, match="distinct"):
        compare(left, left, alignment)
    other_unit = UNIT.model_copy(update={"commit_sha": "b" * 40})
    with pytest.raises(ValueError, match="same revision"):
        compare(left, right.model_copy(update={"unit": other_unit}), alignment)
    missing = Match(left_key="nonexistent", right_key="compatibility")
    with pytest.raises(ValueError, match="missing"):
        compare(left, right, alignment.model_copy(update={"matches": (missing,)}))


@pytest.mark.parametrize(
    ("pairs", "raw", "kappa", "reason"),
    [
        ([], None, None, "NO_PAIRED_UNITS"),
        ([("Y", "Y")] * 3, 1.0, None, "CHANCE_AGREEMENT_ONE"),
        ([("Y", "Y"), ("Y", "N"), ("N", "Y"), ("N", "N")], 0.5, 0.0, None),
        ([("Y", "N"), ("N", "Y")], 0.0, -1.0, None),
        ([("Y", "Y"), ("Y", "Y"), ("Y", "N"), ("N", "N")], 0.75, 0.5, None),
    ],
)
def test_known_nominal_agreement(
    pairs: list[tuple[str, str]],
    raw: float | None,
    kappa: float | None,
    reason: str | None,
) -> None:
    observed = categorical(pairs)
    assert observed.pairs == len(pairs)
    assert observed.raw == raw and observed.kappa == kappa and observed.undefined == reason
    assert sum(observed.left_labels.values()) == sum(observed.right_labels.values()) == len(pairs)
