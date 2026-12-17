import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import TypedDict

from app.analysis.requirement_policy import POLICY_VERSION, RULES, Rule
from app.analysis.vdrd_facts import compare_facts
from app.schemas.requirements import (
    Applicability,
    Category,
    DocumentationRequirement,
    ExtractionResult,
)
from app.schemas.vdrd import (
    AlignmentMethod,
    ComparisonSide,
    DiffCounts,
    Evolution,
    ExtractionStatus,
    RequirementComparison,
    RequirementDiffResult,
    SideState,
    Uncertainty,
)

_RULES = {rule.rule_id: rule for rule in RULES}
POLICY_FINGERPRINT = hashlib.sha256(
    json.dumps(
        {
            "version": POLICY_VERSION,
            "identity_and_fact_format": "phase09-typed-facts",
            "rules": sorted(
                (r.rule_id, r.category, r.required_information, r.confirms_absence) for r in RULES
            ),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
).hexdigest()


class IncompatiblePolicy(ValueError):
    """The two observations do not have a common supported interpretation."""


class _Context(TypedDict):
    requirement_id: str
    category: Category | None
    policy_version: str
    alignment: AlignmentMethod
    base: ComparisonSide
    target: ComparisonSide


@dataclass
class _Index:
    records: dict[str, list[DocumentationRequirement]]
    closed_categories: set[Category]
    manifest: DocumentationRequirement | None

    @classmethod
    def build(cls, snapshot: ExtractionResult) -> "_Index":
        records: dict[str, list[DocumentationRequirement]] = defaultdict(list)
        for req in snapshot.requirements:
            records[req.requirement_id].append(req)
        blocked = {
            cat
            for diagnostic in snapshot.diagnostics
            for cat in diagnostic.categories or list(Category)
        }
        blocked.update(
            req.category
            for req in snapshot.requirements
            if req.applicability == Applicability.UNKNOWN or len(records[req.requirement_id]) != 1
        )
        declarations = records.get("project.identity", [])
        manifest = declarations[0] if len(declarations) == 1 else None
        if (
            manifest is None
            or _rule(manifest) is None
            or not manifest.evidence
            or manifest.applicability != Applicability.APPLICABLE
            or Category.PROJECT in blocked
            or (not snapshot.summary.complete and not snapshot.diagnostics)
        ):
            return cls(records, set(), None)
        return cls(
            records,
            {r.category for r in RULES if r.confirms_absence and r.category not in blocked},
            manifest,
        )

    def side(self, key: str, rule: Rule | None) -> ComparisonSide:
        rows = self.records.get(key, [])
        if len(rows) > 1:
            return ComparisonSide(
                state=SideState.AMBIGUOUS,
                requirements=sorted(rows, key=lambda item: item.model_dump_json()),
            )
        state = SideState(rows[0].applicability.value) if rows else SideState.ABSENT
        proven = (
            rule is not None
            and rule.confirms_absence
            and rule.category in self.closed_categories
            and (
                state == SideState.ABSENT
                or (state == SideState.NOT_APPLICABLE and bool(rows[0].evidence))
            )
        )
        return ComparisonSide(
            state=state,
            requirements=rows,
            absence_confirmed=proven,
            absence_evidence=(
                (rows[0] if rows else self.manifest).evidence
                if proven and self.manifest is not None
                else []
            ),
        )


def _rule(req: DocumentationRequirement) -> Rule | None:
    rule = _RULES.get(req.policy_rule_id)
    if rule is None or (req.category, req.required_information) != (
        rule.category,
        rule.required_information,
    ):
        return None
    key = req.requirement_id
    if key == rule.rule_id or (
        rule.confirms_absence
        and key.startswith(rule.rule_id + ".")
        and len(key) > len(rule.rule_id) + 1
    ):
        return rule
    return None


def _classify(key: str, base: _Index, target: _Index) -> RequirementComparison | None:
    source, dest = base.records.get(key, []), target.records.get(key, [])
    records = [*source, *dest]
    categories = {r.category for r in records}
    rules = {_rule(r) for r in records}
    rule = next(iter(rules)) if len(rules) == 1 else None
    a, b = base.side(key, rule), target.side(key, rule)
    duplicate = SideState.AMBIGUOUS in (a.state, b.state)
    common: _Context = {
        "requirement_id": key,
        "category": next(iter(categories)) if len(categories) == 1 else None,
        "policy_version": POLICY_VERSION,
        "alignment": (
            AlignmentMethod.AMBIGUOUS_ID
            if duplicate
            else AlignmentMethod.EXACT_ID
            if source and dest
            else AlignmentMethod.ONE_SIDED_ID
        ),
        "base": a,
        "target": b,
    }

    def unresolved(reason: Uncertainty, message: str) -> RequirementComparison:
        return RequirementComparison(
            **common, status="UNRESOLVED", uncertainty=reason, explanation=message
        )

    if duplicate:
        return unresolved(Uncertainty.DUPLICATE_ID, "A snapshot has multiple records for this ID.")
    if rule is None:
        return unresolved(
            Uncertainty.INCOMPATIBLE_IDENTITY, "The records do not share rule semantics."
        )
    if SideState.UNKNOWN in (a.state, b.state):
        return unresolved(
            Uncertainty.UNKNOWN_APPLICABILITY, "Applicability is unknown in at least one snapshot."
        )
    if a.absence_confirmed and b.absence_confirmed:
        return None
    if a.absence_confirmed and b.state == SideState.APPLICABLE:
        return RequirementComparison(
            **common,
            evolution=Evolution.ADDED,
            explanation="The base scope confirms absence and the target is applicable.",
        )
    if b.absence_confirmed and a.state == SideState.APPLICABLE:
        return RequirementComparison(
            **common,
            evolution=Evolution.REMOVED,
            explanation="The base is applicable and the target scope confirms absence.",
        )
    if a.state != SideState.APPLICABLE or b.state != SideState.APPLICABLE:
        return unresolved(
            Uncertainty.UNCONFIRMED_ABSENCE, "Comparable discovery does not establish absence."
        )
    changes = compare_facts(source[0].expected_facts, dest[0].expected_facts, rule.category)
    if changes is None:
        return unresolved(
            Uncertainty.FACT_EQUIVALENCE, "Expected facts cannot be compared reliably."
        )
    return RequirementComparison(
        **common,
        evolution=Evolution.MODIFIED if changes else Evolution.UNCHANGED,
        changed_fact_components=changes,
        explanation="Normalized expected facts differ."
        if changes
        else "Normalized expected facts agree.",
    )


def compare_requirements(
    base: ExtractionResult,
    target: ExtractionResult,
    *,
    base_fingerprint: str = POLICY_FINGERPRINT,
    target_fingerprint: str = POLICY_FINGERPRINT,
    max_records: int | None = None,
) -> RequirementDiffResult:
    if max_records is not None and max_records < 1:
        raise ValueError("The comparison record budget must be positive")
    if base.repository_id != target.repository_id:
        raise IncompatiblePolicy("Requirement snapshots must belong to the same repository")
    for snapshot, fingerprint in ((base, base_fingerprint), (target, target_fingerprint)):
        if (
            snapshot.policy_version != POLICY_VERSION
            or fingerprint != POLICY_FINGERPRINT
            or any(req.policy_version != POLICY_VERSION for req in snapshot.requirements)
        ):
            raise IncompatiblePolicy(
                "Requirement snapshots must share the supported policy and fingerprint"
            )

    left, right = _Index.build(base), _Index.build(target)
    records: list[RequirementComparison] = []
    totals: Counter[Evolution | None] = Counter()
    excluded = omitted = 0
    for key in sorted(left.records.keys() | right.records.keys()):
        record = _classify(key, left, right)
        if record is None:
            excluded += 1
            continue
        totals[record.evolution] += 1
        if max_records is not None and len(records) >= max_records:
            omitted += 1
        else:
            records.append(record)
    return RequirementDiffResult(
        repository_id=base.repository_id,
        policy_version=POLICY_VERSION,
        policy_fingerprint=POLICY_FINGERPRINT,
        base=ExtractionStatus(
            commit_sha=base.commit_sha, summary=base.summary, diagnostics=base.diagnostics
        ),
        target=ExtractionStatus(
            commit_sha=target.commit_sha, summary=target.summary, diagnostics=target.diagnostics
        ),
        counts=DiffCounts(
            added=totals[Evolution.ADDED],
            removed=totals[Evolution.REMOVED],
            modified=totals[Evolution.MODIFIED],
            unchanged=totals[Evolution.UNCHANGED],
            unresolved=totals[None],
            excluded_non_applicable=excluded,
        ),
        records=records,
        omitted_records=omitted,
    )
