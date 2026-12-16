from collections import defaultdict
from dataclasses import dataclass

from app.analysis.requirement_facts import Declaration, Extraction
from app.schemas.requirements import (
    Applicability,
    Category,
    DocumentationRequirement,
    FactState,
    FactValue,
    Issue,
    Method,
    RepositoryFact,
    RequirementEvidence,
)

POLICY_VERSION = "0.1.0"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    category: Category
    required_information: str
    confirms_absence: bool = False


RULES = (
    Rule(
        "project.identity", Category.PROJECT, "Identify the declared project or distribution name."
    ),
    Rule("runtime.python", Category.RUNTIME, "State the declared Python version constraint."),
    Rule(
        "installation.packaging",
        Category.INSTALLATION,
        "Describe the declared packaging prerequisites and build backend.",
    ),
    Rule(
        "dependency",
        Category.DEPENDENCY,
        "Describe the role of the declared dependency group for setup or use.",
        confirms_absence=True,
    ),
    Rule(
        "cli",
        Category.CLI,
        "Identify the declared public console command and its entry point.",
        confirms_absence=True,
    ),
    Rule(
        "configuration.env",
        Category.CONFIGURATION,
        "Describe the example environment key and verify when it is needed.",
    ),
)


def unique_evidence(evidence: list[RequirementEvidence]) -> list[RequirementEvidence]:
    by_identity = {item.model_dump_json(): item for item in evidence}
    return sorted(
        by_identity.values(),
        key=lambda item: (item.path, tuple(item.location), item.start_line or 0, item.method),
    )


def evaluate(result: Extraction) -> tuple[list[RepositoryFact], list[DocumentationRequirement]]:
    candidates: dict[str, list[Declaration]] = defaultdict(list)
    spellings: dict[str, set[str]] = defaultdict(set)
    requirement_facts: dict[str, list[RepositoryFact]] = defaultdict(list)
    source_facts: dict[str, list[RepositoryFact]] = defaultdict(list)
    facts: list[RepositoryFact] = []
    local_issues: dict[str, set[Issue]] = defaultdict(set)
    for declaration in result.declarations:
        candidates[declaration.fact_id].append(declaration)
        if declaration.scope_spelling:
            spellings[declaration.requirement_id].add(declaration.scope_spelling)
    for req_id, names in spellings.items():
        if len(names) > 1:
            local_issues[req_id].add(Issue.IDENTITY_COLLISION)

    for fact_id, group in sorted(candidates.items()):
        first = group[0]
        alternatives = {item.value.model_dump_json(): item.value for item in group}
        evidence = unique_evidence([item.evidence for item in group])
        derived = all(item.method == Method.PYTHON_AST for item in evidence)
        if len(alternatives) > 1:
            state = FactState.CONFLICTING
            local_issues[first.requirement_id].add(Issue.CONFLICTING_DECLARATION)
        elif Issue.IDENTITY_COLLISION in local_issues[first.requirement_id]:
            state = FactState.UNRESOLVED
        else:
            state = FactState.DERIVED if derived else FactState.DECLARED
        fact = RepositoryFact(
            fact_id=fact_id,
            category=first.category,
            state=state,
            alternatives=[alternatives[key] for key in sorted(alternatives)],
            evidence=evidence,
        )
        facts.append(fact)
        if derived:
            source_facts[first.requirement_id].append(fact)
        else:
            requirement_facts[first.requirement_id].append(fact)

    established_manifest = (
        "project.identity" in requirement_facts
        and requirement_facts["project.identity"][0].state == FactState.DECLARED
        and not any(Category.PROJECT in diagnostic.categories for diagnostic in result.diagnostics)
    )
    requirements: list[DocumentationRequirement] = []
    for rule in RULES:
        by_id = {
            rid: associated
            for rid, associated in requirement_facts.items()
            if associated[0].category == rule.category
        }
        for req_id, known in sorted(by_id.items()) if by_id else [(rule.rule_id, [])]:
            issues = {
                diagnostic.code
                for diagnostic in result.diagnostics
                if rule.category in diagnostic.categories
            } | local_issues[req_id]
            # A valid declaration establishes the console obligation even if its callable
            # could not be resolved by the optional static corroboration.
            blocking = issues - {Issue.UNRESOLVED_TARGET}
            expected: list[FactValue] = []
            if blocking:
                applicability = Applicability.UNKNOWN
            elif known:
                applicability = Applicability.APPLICABLE
                expected = [fact.alternatives[0] for fact in known]
            elif rule.confirms_absence and established_manifest:
                applicability = Applicability.NOT_APPLICABLE
                known = requirement_facts["project.identity"]
            else:
                applicability = Applicability.UNKNOWN
                issues.add(Issue.MISSING_EVIDENCE)
            linked = [*known, *source_facts.get(req_id, [])]
            evidence = unique_evidence([item for fact in linked for item in fact.evidence])
            requirements.append(
                DocumentationRequirement(
                    requirement_id=req_id,
                    category=rule.category,
                    required_information=rule.required_information,
                    applicability=applicability,
                    policy_rule_id=rule.rule_id,
                    policy_version=POLICY_VERSION,
                    expected_facts=expected,
                    fact_ids=[fact.fact_id for fact in linked],
                    evidence=evidence,
                    methods=sorted({item.method for item in evidence}),
                    limitations=sorted(issues),
                )
            )
    return facts, sorted(requirements, key=lambda req: req.requirement_id)
