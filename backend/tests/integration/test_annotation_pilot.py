import json
from pathlib import Path

import pytest
from conftest import git

from app.analysis.requirement_extraction import RequirementExtractionService
from app.ingestion.repository_service import RepositoryService
from app.schemas.requirements import Applicability, Category, Issue
from research_annotations.__main__ import main
from research_annotations.schema import (
    Alignment,
    Confidence,
    Evidence,
    Match,
    Packet,
    Priority,
    Reference,
)

MANIFEST = """[project]
name = "pilot-tool"
requires-python = ">=3.10"
dependencies = ["fastapi>=0.115"]
[project.optional-dependencies]
http = ["httpx>=1"]
[project.scripts]
pilot = "tool:main"
"""


def label(key: str, category: Category, path: str, line: int, fact: str | None) -> Reference:
    return Reference(
        semantic_key=key,
        category=category,
        required_information=key,
        expected_facts=(fact,) if fact is not None else (),
        applicability=Applicability.APPLICABLE if fact is not None else Applicability.UNKNOWN,
        priority=Priority.CONDITIONAL,
        evidence=(Evidence(path=path, start_line=line, end_line=line),),
        confidence=Confidence.HIGH if fact is not None else Confidence.LOW,
        reason="Scripted pilot input; this is not a human reference assessment",
    )


def test_pilot_cli_and_policy_on_two_no_readme_snapshots(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--template=", "--initial-branch=main")
    (repo / "pyproject.toml").write_text(MANIFEST, encoding="utf-8")
    (repo / "tool.py").write_text("def main():\n    pass\n", encoding="utf-8")
    git(repo, "add", "--", "pyproject.toml", "tool.py")
    git(repo, "commit", "--no-gpg-sign", "-m", "Synthetic base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "pyproject.toml").write_text(
        MANIFEST.replace(">=3.10", ">=3.12").replace(
            'dependencies = ["fastapi>=0.115"]', 'dynamic = ["dependencies"]'
        ),
        encoding="utf-8",
    )
    (repo / "setup.cfg").write_text("[options]\npython_requires = >=3.11\n", encoding="utf-8")
    (repo / ".env.example").write_text("PILOT_PROFILE=\n", encoding="utf-8")
    git(repo, "add", "--", "pyproject.toml", "setup.cfg", ".env.example")
    git(repo, "commit", "--no-gpg-sign", "-m", "Synthetic target")
    target = git(repo, "rev-parse", "HEAD")
    assert not list(repo.glob("README*"))

    extraction = RequirementExtractionService(RepositoryService({"repo-001": repo}))
    original = {r.requirement_id: r for r in extraction.extract("repo-001", base).requirements}
    changed = {r.requirement_id: r for r in extraction.extract("repo-001", target).requirements}
    assert original["runtime.python"].expected_facts[0].constraint == ">=3.10"
    assert changed["runtime.python"].applicability == Applicability.UNKNOWN
    assert Issue.CONFLICTING_DECLARATION in changed["runtime.python"].limitations
    assert original["dependency.runtime"].applicability == Applicability.APPLICABLE
    assert changed["dependency.optional.http"].applicability == Applicability.UNKNOWN
    assert Issue.DYNAMIC_DECLARATION in changed["dependency.optional.http"].limitations
    assert original["configuration.env"].applicability == Applicability.UNKNOWN
    assert changed["configuration.env.PILOT_PROFILE"].expected_facts[0].scope == "example_key"
    assert original["cli.pilot"].expected_facts == changed["cli.pilot"].expected_facts

    # The synthetic labels are authored independently of the extractor return values.
    manifest, category = "pyproject.toml", Category.RUNTIME
    console = label("console", Category.CLI, manifest, 8, "pilot = tool:main")
    rows = {
        base: (
            (label("python", category, manifest, 3, ">=3.10"), console),
            (console, label("compatibility", category, manifest, 3, ">=3.10")),
        ),
        target: (
            (label("python", category, "setup.cfg", 2, None), console),
            (
                console,
                label("compatibility", category, manifest, 3, ">=3.12"),
                label("profile", Category.CONFIGURATION, ".env.example", 1, None),
            ),
        ),
    }
    for revision, refs in rows.items():
        packets = []
        for index, entries in enumerate(refs, 1):
            assert (
                main(
                    [
                        "template",
                        "--repository-id",
                        "repo-001",
                        "--commit-sha",
                        revision,
                        "--reviewer-id",
                        f"reviewer-{index:03d}",
                        "--origin",
                        "SYNTHETIC",
                    ]
                )
                == 0
            )
            template = Packet.model_validate_json(capsys.readouterr().out)
            assert not template.complete and not template.references
            complete = template.model_copy(update={"complete": True, "references": entries})
            path = tmp_path / f"packet-{index}.json"
            path.write_text(complete.model_dump_json(), encoding="utf-8")
            assert main(["validate", str(path), "--repository", str(repo)]) == 0
            first = capsys.readouterr().out
            reverse = complete.model_copy(update={"references": entries[::-1]})
            path.write_text(reverse.model_dump_json(), encoding="utf-8")
            assert main(["validate", str(path), "--repository", str(repo)]) == 0
            assert capsys.readouterr().out == first
            packets.append(complete)

        alignment = Alignment(
            unit=packets[0].unit,
            left_reviewer=packets[0].reviewer_id,
            right_reviewer=packets[1].reviewer_id,
            decision="SCRIPTED_FIXTURE",
            matches=(
                Match(left_key="python", right_key="compatibility"),
                Match(left_key="console", right_key="console"),
            ),
        )
        align = tmp_path / "alignment.json"
        align.write_text(alignment.model_dump_json(), encoding="utf-8")
        command = [
            "compare",
            str(tmp_path / "packet-1.json"),
            str(tmp_path / "packet-2.json"),
            str(align),
            "--repository",
            str(repo),
        ]
        assert main(command) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["unit"]["origin"] == "SYNTHETIC" and result["matched"] == 2
        assert result["same_key_matches"] == result["renamed_key_matches"] == 1
        assert result["discovery_jaccard"] == (1.0 if revision == base else pytest.approx(2 / 3))
        assert result["applicability"]["raw"] == (1.0 if revision == base else 0.5)
        assert result["expected_fact_pairs"] == (2 if revision == base else 1)
        assert result["expected_fact_raw"] == 1.0
        assert result["right_only"] == ([] if revision == base else ["profile"])
        assert result["disagreements"] == (
            []
            if revision == base
            else [
                {"fields": ["applicability"], "left_key": "python", "right_key": "compatibility"},
            ]
        )

        packet = packets[0]
        invalid = label("late", Category.CONFIGURATION, ".env.example", 99, None)
        bad = tmp_path / "bad.json"
        bad.write_text(
            packet.model_copy(update={"references": (invalid,)}).model_dump_json(),
            encoding="utf-8",
        )
        assert main(["validate", str(bad), "--repository", str(repo)]) == 2
        assert "outside the pinned" in capsys.readouterr().err
