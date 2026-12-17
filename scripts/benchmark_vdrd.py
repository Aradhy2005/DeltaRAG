"""Measure the pure VDRD comparator on bounded, synthetic inputs."""

import argparse
import json
import platform
import statistics
import tracemalloc
from time import perf_counter

from app.analysis.requirement_policy import POLICY_VERSION, RULES
from app.analysis.vdrd import compare_requirements
from app.schemas.requirements import (
    Applicability,
    Category,
    DocumentationRequirement,
    ExtractionResult,
    ExtractionSummary,
    FactValue,
    Method,
    RequirementEvidence,
)
from app.schemas.vdrd import DiffCounts

SIZES = (100, 1_000, 10_000)


def snapshot(
    start: int,
    size: int,
    *,
    target: bool,
    uncertainty: bool = False,
) -> ExtractionResult:
    sha = ("b" if target else "a") * 40
    evidence = RequirementEvidence(
        repository_id="synthetic",
        commit_sha=sha,
        path="pyproject.toml",
        location=["project"],
        method=Method.TOML,
        support="Scripted evidence",
    )
    rules = {rule.category: rule for rule in RULES}

    def row(
        category: Category,
        key: str,
        facts: list[FactValue],
        status: Applicability,
    ) -> DocumentationRequirement:
        rule = rules[category]
        return DocumentationRequirement(
            requirement_id=key,
            category=category,
            required_information=rule.required_information,
            policy_rule_id=rule.rule_id,
            policy_version=POLICY_VERSION,
            applicability=status,
            expected_facts=facts,
            fact_ids=[],
            evidence=[evidence],
            methods=[Method.TOML],
            limitations=[],
        )

    rows = [
        row(
            Category.PROJECT,
            "project.identity",
            [FactValue(name="benchmark")],
            Applicability.APPLICABLE,
        ),
    ]
    for index in range(start, start + size - 1):
        unknown = uncertainty and target and start <= index < start + size // 4
        changed = target and start <= index < start + size // 4
        rows.append(
            row(
                Category.CLI,
                f"cli.command-{index}",
                []
                if unknown
                else [
                    FactValue(name=f"command-{index}", target="cli:new" if changed else "cli:old")
                ],
                Applicability.UNKNOWN if unknown else Applicability.APPLICABLE,
            )
        )
    return ExtractionResult(
        repository_id="synthetic",
        commit_sha=sha,
        policy_version=POLICY_VERSION,
        facts=[],
        requirements=rows,
        diagnostics=[],
        summary=ExtractionSummary(
            complete=True,
            files_read=0,
            fact_count=0,
            not_applicable=0,
            applicable=sum(r.applicability == Applicability.APPLICABLE for r in rows),
            unknown=sum(r.applicability == Applicability.UNKNOWN for r in rows),
        ),
    )


def measure(size: int, repetitions: int, *, uncertainty: bool = False) -> dict[str, object]:
    shift = size // 4
    base = snapshot(0, size, target=False)
    target = snapshot(shift, size, target=True, uncertainty=uncertainty)
    warm = compare_requirements(base, target)
    expected = (
        DiffCounts(added=shift, unchanged=size // 2, unresolved=shift * 2)
        if uncertainty
        else DiffCounts(added=shift, removed=shift, modified=shift, unchanged=size // 2)
    )
    if warm.counts != expected:
        raise AssertionError(f"Unexpected distribution: {warm.counts}")
    samples = []
    for _ in range(repetitions):
        before = perf_counter()
        result = compare_requirements(base, target)
        samples.append((perf_counter() - before) * 1000)
        if result.counts != expected:
            raise AssertionError("Non-reproducible benchmark counts")
    tracemalloc.start()
    try:
        compare_requirements(base, target)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {
        "scenario": "uncertainty" if uncertainty else "determinate",
        "base_size": size,
        "target_size": size,
        "two_sided_ids": size - shift,
        "counts": expected.model_dump(),
        "warmups": 1,
        "repetitions": repetitions,
        "median_ms": round(statistics.median(samples), 3),
        "min_ms": round(min(samples), 3),
        "max_ms": round(max(samples), 3),
        "peak_traced_bytes": peak,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, choices=range(3, 10), default=5)
    args = parser.parse_args()
    cases = [measure(size, args.repetitions) for size in SIZES]
    cases.append(measure(1_000, args.repetitions, uncertainty=True))
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.system(),
                "architecture": platform.machine(),
                "cases": cases,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
