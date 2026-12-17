import pytest

from app.analysis.requirement_policy import POLICY_VERSION, RULES
from app.analysis.vdrd import IncompatiblePolicy, compare_requirements
from app.analysis.vdrd_facts import compare_facts, typed_value
from app.schemas.requirements import (
    Applicability,
    Category,
    DocumentationRequirement,
    ExtractionDiagnostic,
    ExtractionResult,
    ExtractionSummary,
    FactValue,
    Issue,
    Method,
    RequirementEvidence,
)
from app.schemas.vdrd import Evolution, SideState, Uncertainty

RULE = {r.category: r for r in RULES}


def record(
    cat: Category,
    key: str,
    state: Applicability = Applicability.APPLICABLE,
    *,
    fact: FactValue | None = None,
) -> DocumentationRequirement:
    rule = RULE[cat]
    return DocumentationRequirement(
        requirement_id=key,
        category=cat,
        required_information=rule.required_information,
        policy_rule_id=rule.rule_id,
        policy_version=POLICY_VERSION,
        applicability=state,
        expected_facts=[fact or FactValue(name=key)] if state == Applicability.APPLICABLE else [],
        fact_ids=[],
        methods=[Method.TOML],
        limitations=[],
        evidence=[
            RequirementEvidence(
                repository_id="demo",
                commit_sha="a" * 40,
                path="pyproject.toml",
                location=["project"],
                method=Method.TOML,
                support="Synthetic fixture",
            )
        ],
    )


def snapshot(
    *rows: DocumentationRequirement,
    complete: bool = True,
    diagnostics: list[ExtractionDiagnostic] | None = None,
    named: bool = True,
) -> ExtractionResult:
    return ExtractionResult(
        repository_id="demo",
        commit_sha="a" * 40,
        policy_version=POLICY_VERSION,
        facts=[],
        requirements=[record(Category.PROJECT, "project.identity"), *rows] if named else list(rows),
        diagnostics=diagnostics or [],
        summary=ExtractionSummary(
            complete=complete,
            files_read=1,
            fact_count=0,
            applicable=0,
            not_applicable=0,
            unknown=0,
        ),
    )


@pytest.mark.parametrize(
    ("left", "right", "evolution", "uncertainty"),
    [
        ("APPLICABLE", "APPLICABLE", "UNCHANGED", None),
        ("APPLICABLE", "NOT_APPLICABLE", "REMOVED", None),
        ("APPLICABLE", "UNKNOWN", None, "UNKNOWN_APPLICABILITY"),
        ("APPLICABLE", None, "REMOVED", None),
        ("NOT_APPLICABLE", "APPLICABLE", "ADDED", None),
        ("NOT_APPLICABLE", "NOT_APPLICABLE", None, None),
        ("NOT_APPLICABLE", "UNKNOWN", None, "UNKNOWN_APPLICABILITY"),
        ("NOT_APPLICABLE", None, None, None),
        ("UNKNOWN", "APPLICABLE", None, "UNKNOWN_APPLICABILITY"),
        ("UNKNOWN", "NOT_APPLICABLE", None, "UNKNOWN_APPLICABILITY"),
        ("UNKNOWN", "UNKNOWN", None, "UNKNOWN_APPLICABILITY"),
        ("UNKNOWN", None, None, "UNKNOWN_APPLICABILITY"),
        (None, "APPLICABLE", "ADDED", None),
        (None, "NOT_APPLICABLE", None, None),
        (None, "UNKNOWN", None, "UNKNOWN_APPLICABILITY"),
    ],
)
def test_applicability_table_with_closed_discovery(
    left: str | None,
    right: str | None,
    evolution: str | None,
    uncertainty: str | None,
) -> None:
    key = "cli.tool"
    a = snapshot(*([record(Category.CLI, key, Applicability(left))] if left else []))
    b = snapshot(*([record(Category.CLI, key, Applicability(right))] if right else []))
    report = compare_requirements(a, b)
    if evolution is None and uncertainty is None:
        assert report.counts.excluded_non_applicable == 1
        assert {r.requirement_id for r in report.records} == {"project.identity"}
    else:
        found = next(r for r in report.records if r.requirement_id == key)
        assert (found.evolution, found.uncertainty) == (evolution, uncertainty)
        assert found.base.state == (left or SideState.ABSENT)
        assert found.target.state == (right or SideState.ABSENT)


def test_no_false_add_for_unconfirmed_or_blocked_absence() -> None:
    current = snapshot(record(Category.CLI, "cli.tool"))
    cases = [
        snapshot(complete=False),
        snapshot(named=False),
        snapshot(
            complete=False,
            diagnostics=[
                ExtractionDiagnostic(code=Issue.UNSUPPORTED_FORMAT, categories=[Category.CLI]),
            ],
        ),
        snapshot(record(Category.CLI, "cli.other", Applicability.UNKNOWN)),
    ]
    for base in cases:
        row = next(
            r for r in compare_requirements(base, current).records if r.requirement_id == "cli.tool"
        )
        assert row.uncertainty == Uncertainty.UNCONFIRMED_ABSENCE
        assert not row.base.absence_confirmed


def test_duplicates_conflicting_identity_and_incompatible_policies() -> None:
    cli = record(Category.CLI, "cli.one")
    b = snapshot(cli)
    duplicate = compare_requirements(snapshot(cli, cli), b)
    assert duplicate.records[0].uncertainty == Uncertainty.DUPLICATE_ID
    assert len(duplicate.records[0].base.requirements) == 2
    wrong = record(Category.DEPENDENCY, "cli.one")
    assert (
        compare_requirements(snapshot(wrong), b).records[0].uncertainty
        == Uncertainty.INCOMPATIBLE_IDENTITY
    )
    with pytest.raises(IncompatiblePolicy):
        compare_requirements(b, b, target_fingerprint="different")
    with pytest.raises(IncompatiblePolicy):
        compare_requirements(b, b.model_copy(update={"policy_version": "0.9.0"}))
    with pytest.raises(IncompatiblePolicy):
        compare_requirements(b, b.model_copy(update={"repository_id": "other"}))


def test_disjoint_partition_order_independence_and_reversal() -> None:
    before = record(
        Category.RUNTIME, "runtime.python", fact=FactValue(name="python", constraint=">=3.10")
    )
    after = record(
        Category.RUNTIME, "runtime.python", fact=FactValue(name="python", constraint=">=3.12")
    )
    old = record(Category.CLI, "cli.old")
    new = record(Category.CLI, "cli.new")
    a, b = snapshot(before, old), snapshot(new, after)
    report = compare_requirements(a, b)
    mapping = {r.requirement_id: r.evolution for r in report.records}
    assert mapping == {
        "cli.new": Evolution.ADDED,
        "cli.old": Evolution.REMOVED,
        "project.identity": Evolution.UNCHANGED,
        "runtime.python": Evolution.MODIFIED,
    }
    assert len(mapping) == len(report.records)
    assert set(mapping) == {r.requirement_id for r in a.requirements + b.requirements}
    shuffled = a.model_copy(update={"requirements": list(reversed(a.requirements))})
    assert compare_requirements(shuffled, b) == report
    reverse = compare_requirements(b, a)
    assert reverse.records[0].evolution == Evolution.REMOVED
    assert reverse.records[1].evolution == Evolution.ADDED
    assert reverse.records[-1].base == report.records[-1].target
    assert reverse.records[-1].target == report.records[-1].base
    limited = compare_requirements(a, b, max_records=1)
    assert limited.omitted_records == 3 and limited.counts == report.counts
    assert not report.rename_alignment


def test_normalization_and_unresolved_equivalence() -> None:
    left = [
        FactValue(name="My_Pkg", scope="runtime", constraint=">=3.10,<4", extras=["Foo", "Bar"]),
        FactValue(name="other", scope="runtime"),
    ]
    right = [
        left[1],
        FactValue(name="my-pkg", scope="runtime", constraint="<4,>=3.10", extras=["bar", "foo"]),
    ]
    assert compare_facts(left, right, Category.DEPENDENCY) == []
    simple = FactValue(name="python", constraint=">=3.10")
    assert (
        compare_facts([simple], [FactValue(name="python", constraint=">=3.10.0")], Category.RUNTIME)
        == []
    )
    before = record(Category.RUNTIME, "runtime.python", fact=simple)
    after = record(
        Category.RUNTIME, "runtime.python", fact=FactValue(name="python", constraint=">=3.10,<4")
    )
    assert (
        compare_requirements(snapshot(before), snapshot(after)).records[-1].uncertainty
        == Uncertainty.FACT_EQUIVALENCE
    )
    changed_evidence = before.evidence[0].model_copy(update={"location": ["other"]})
    moved = before.model_copy(update={"evidence": [changed_evidence]})
    assert (
        compare_requirements(snapshot(before), snapshot(moved)).records[-1].evolution
        == Evolution.UNCHANGED
    )
    assert compare_facts([*left, left[0]], right, Category.DEPENDENCY) is None
    assert typed_value({"b": [1, 2], "a": True}) == typed_value({"a": True, "b": [1, 2]})
    assert typed_value({"a": True}) != typed_value({"a": 1})
    assert typed_value([1, 2]) != typed_value([2, 1])
