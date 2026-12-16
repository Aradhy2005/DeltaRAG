import pytest

from app.analysis.requirement_facts import Extraction, Source, parse_metadata
from app.analysis.requirement_policy import evaluate
from app.schemas.requirements import Applicability, FactState, Issue, Method

SHA = "a" * 40


def facts_from(*documents: tuple[str, Method, bytes]) -> Extraction:
    extraction = Extraction("demo", SHA)
    for path, method, data in documents:
        parse_metadata(Source(extraction, path, method), data)
    return extraction


def test_toml_and_legacy_declarations_are_normalized_and_deduplicated() -> None:
    data = facts_from(
        (
            "pyproject.toml",
            Method.TOML,
            b"""
[project]
name = "Demo_Tool"
requires-python = " >= 3.10, < 4 "
dependencies = ["Fast_API >= 1, < 2", "fast-api<2,>=1"]
[project.optional-dependencies]
Http = ["httpx[CLI,TLS]>=1"]
[dependency-groups]
lint = ["ruff"]
[project.scripts]
"demo.tool" = "demo:main"
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"
""",
        ),
        (
            "setup.cfg",
            Method.INI,
            b"""
[metadata]
name = demo-tool
[options]
python_requires = <4,>=3.10
install_requires = fast-api>=1,<2
""",
        ),
        ("requirements-dev.txt", Method.REQUIREMENTS, b"pytest>=9 # developer tools\n"),
    )
    facts, requirements = evaluate(data)
    by_id = {item.requirement_id: item for item in requirements}
    assert list(by_id) == sorted(by_id)
    assert by_id["project.identity"].expected_facts[0].name == "demo-tool"
    assert by_id["runtime.python"].expected_facts[0].constraint == "<4,>=3.10"
    assert len(by_id["runtime.python"].evidence) == 2
    runtime = by_id["dependency.runtime"]
    assert len(runtime.expected_facts) == 1
    assert len(runtime.evidence) == 3
    assert runtime.expected_facts[0].name == "fast-api"
    assert by_id["dependency.optional.http"].expected_facts[0].extras == ["cli", "tls"]
    assert by_id["dependency.development.lint"].expected_facts[0].name == "ruff"
    assert by_id["dependency.development.requirements"].evidence[0].start_line == 1
    assert by_id["installation.packaging"].expected_facts[0].name == "setuptools.build_meta"
    assert by_id["cli.demo%2Etool"].expected_facts[0].target == "demo:main"
    assert all(fact.state == FactState.DECLARED for fact in facts)


@pytest.mark.parametrize(
    ("content", "requirement", "applicability", "issue"),
    [
        (b'[project]\nname="demo"\n', "cli", Applicability.NOT_APPLICABLE, None),
        (
            b'[project]\nname="demo"\n',
            "runtime.python",
            Applicability.UNKNOWN,
            Issue.MISSING_EVIDENCE,
        ),
        (
            b'[project]\nname="demo"\ndynamic=["scripts"]\n',
            "cli",
            Applicability.UNKNOWN,
            Issue.DYNAMIC_DECLARATION,
        ),
        (b'[project\nname="bad"\\n', "cli", Applicability.UNKNOWN, Issue.MALFORMED_SOURCE),
        (b'[tool.poetry]\nname="demo"\n', "cli", Applicability.UNKNOWN, Issue.UNSUPPORTED_FORMAT),
        (
            b'[project]\nname="demo"\ndependencies=["pkg @ https://example.test"]\n',
            "dependency",
            Applicability.UNKNOWN,
            Issue.UNSUPPORTED_DECLARATION,
        ),
        (
            b'[dependency-groups]\na=[{include-group="b"}]\n',
            "dependency",
            Applicability.UNKNOWN,
            Issue.UNSUPPORTED_DECLARATION,
        ),
    ],
)
def test_applicability_requires_supported_complete_evidence(
    content: bytes,
    requirement: str,
    applicability: Applicability,
    issue: Issue | None,
) -> None:
    _, requirements = evaluate(facts_from(("pyproject.toml", Method.TOML, content)))
    actual = next(item for item in requirements if item.requirement_id == requirement)
    assert actual.applicability == applicability
    assert actual.limitations == ([issue] if issue else [])


def test_conflicts_and_normalized_group_collisions_are_unresolved() -> None:
    extraction = facts_from(
        (
            "pyproject.toml",
            Method.TOML,
            b"""
[project]
name = "demo"
requires-python = ">=3.12"
[project.optional-dependencies]
data_io = ["httpx>=1"]
data-io = ["httpx>=1"]
[project.scripts]
Demo = "demo:main"
demo = "demo:main"
""",
        ),
        ("setup.cfg", Method.INI, b"[options]\npython_requires = >=3.10\n"),
    )
    facts, requirements = evaluate(extraction)
    by_id = {item.requirement_id: item for item in requirements}
    runtime = by_id["runtime.python"]
    assert runtime.applicability == Applicability.UNKNOWN
    assert runtime.expected_facts == []
    assert runtime.limitations == [Issue.CONFLICTING_DECLARATION]
    collided = by_id["dependency.optional.data-io"]
    assert collided.applicability == Applicability.UNKNOWN
    assert collided.limitations == [Issue.IDENTITY_COLLISION]
    assert (
        next(fact for fact in facts if fact.fact_id == "runtime.python").state
        == FactState.CONFLICTING
    )
    assert (
        next(fact for fact in facts if fact.fact_id.endswith("data-io.httpx")).state
        == FactState.UNRESOLVED
    )
    assert {"cli.Demo", "cli.demo"} <= by_id.keys()


def test_configuration_example_only_exposes_keys_and_coordinates() -> None:
    result = facts_from(
        (
            ".env.example",
            Method.ENV_EXAMPLE,
            b"# example\nexport SERVICE_TOKEN='synthetic-credential-value'\nMODE=production\n",
        )
    )
    _, requirements = evaluate(result)
    key = next(
        item for item in requirements if item.requirement_id == "configuration.env.SERVICE_TOKEN"
    )
    assert key.expected_facts[0].scope == "example_key"
    assert key.expected_facts[0].constraint is None
    assert key.evidence[0].start_line == key.evidence[0].end_line == 2
    assert "synthetic-credential-value" not in key.model_dump_json()
