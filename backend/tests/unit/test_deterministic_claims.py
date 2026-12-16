from pathlib import Path

import pytest

from app.detection.deterministic_claims import claim_transition, compare_claim, verify_revision
from app.detection.verification_evidence import SnapshotEvidence
from app.ingestion.exceptions import InvalidSnapshotPath
from app.ingestion.file_classifier import classify_file
from app.ingestion.repository_service import RepositoryService
from app.schemas.repository import ObjectKind, SnapshotFile
from app.schemas.verification import (
    ClaimAssertion,
    ClaimKind,
    ClaimStatus,
    ClaimTransition,
    ClaimUncertainty,
    ClaimVerification,
    EvidenceType,
    VerificationState,
)

BASE = "a" * 40
HEAD = "b" * 40
S = ClaimStatus
T = ClaimTransition


class FixtureSnapshots(SnapshotEvidence):
    def __init__(self, sources: dict[tuple[str, str], str]) -> None:
        super().__init__(RepositoryService({}), Path("."), "fixture", BASE, HEAD)
        self.sources = sources

    def read(self, sha: str, path: str) -> str | None:
        text = self.sources.get((sha, path))
        self.trees.setdefault(sha, {})
        if text is not None:
            self.trees[sha][path] = SnapshotFile(
                path=path,
                object_id="e" * 40,
                mode="100644",
                kind=ObjectKind.FILE,
                category=classify_file(path),
                size_bytes=len(text.encode()),
            )
        return text


@pytest.mark.parametrize(
    ("base", "target", "transition"),
    [
        (S.SUPPORTED, S.SUPPORTED, T.REMAINS_SUPPORTED),
        (S.SUPPORTED, S.CONTRADICTED, T.NEWLY_CONTRADICTED),
        (S.SUPPORTED, S.UNKNOWN, T.CURRENT_SUPPORT_UNKNOWN),
        (S.CONTRADICTED, S.SUPPORTED, T.CONTRADICTION_RESOLVED),
        (S.CONTRADICTED, S.CONTRADICTED, T.REMAINS_CONTRADICTED),
        (S.CONTRADICTED, S.UNKNOWN, T.CURRENT_CONTRADICTION_UNKNOWN),
        (S.UNKNOWN, S.SUPPORTED, T.SUPPORTED_WITH_UNKNOWN_HISTORY),
        (S.UNKNOWN, S.CONTRADICTED, T.CONTRADICTED_WITH_UNKNOWN_HISTORY),
        (S.UNKNOWN, S.UNKNOWN, T.BOTH_UNKNOWN),
    ],
)
def test_all_temporal_transitions(
    base: ClaimStatus, target: ClaimStatus, transition: ClaimTransition
) -> None:
    assert claim_transition(base, target) == transition


@pytest.mark.parametrize(
    ("kind", "path", "selector", "expected", "text", "status", "reason"),
    [
        (
            ClaimKind.CONFIGURATION,
            "app.toml",
            "server.port",
            8000,
            "[server]\nport=8000",
            S.SUPPORTED,
            None,
        ),
        (
            ClaimKind.CONFIGURATION,
            "app.toml",
            "server.port",
            8000,
            "[server]\nport=9000",
            S.CONTRADICTED,
            None,
        ),
        (
            ClaimKind.CONFIGURATION,
            "app.toml",
            "server.port",
            1,
            "[server]\nport=true",
            S.CONTRADICTED,
            None,
        ),
        (
            ClaimKind.PYTHON_REQUIREMENT,
            "pyproject.toml",
            "project.requires-python",
            "<4, >=3.12",
            '[project]\nrequires-python = ">=3.12,<4"',
            S.SUPPORTED,
            None,
        ),
        (
            ClaimKind.DEPENDENCY,
            "pyproject.toml",
            "Some_Package",
            ">=1,<3",
            '[project]\ndependencies=["some-package<3,>=1"]',
            S.SUPPORTED,
            None,
        ),
        (
            ClaimKind.DEPENDENCY,
            "pyproject.toml",
            "Some_Package",
            ">=1",
            '[project]\ndependencies=["some-package>=2"]',
            S.CONTRADICTED,
            None,
        ),
        (
            ClaimKind.DEPENDENCY,
            "pyproject.toml",
            "Some_Package",
            ">=1",
            '[project]\ndependencies=["some-package>=2", "Some_Package>=1"]',
            S.UNKNOWN,
            ClaimUncertainty.CONFLICTING_DECLARATIONS,
        ),
        (
            ClaimKind.DEPENDENCY,
            "pyproject.toml",
            "Some_Package",
            ">=1",
            """[project]\ndependencies=["some-package>=1; sys_platform == 'win32'"]""",
            S.UNKNOWN,
            ClaimUncertainty.UNSUPPORTED_DECLARATION,
        ),
        (ClaimKind.CONSTANT, "app.py", "TIMEOUT", -5, "TIMEOUT = -5\n", S.SUPPORTED, None),
        (
            ClaimKind.CONSTANT,
            "app.py",
            "TIMEOUT",
            5,
            "TIMEOUT = get_value()\n",
            S.UNKNOWN,
            ClaimUncertainty.UNSUPPORTED_DECLARATION,
        ),
        (
            ClaimKind.CONSTANT,
            "app.py",
            "TIMEOUT",
            5,
            "TIMEOUT = 5\nTIMEOUT = 7\n",
            S.UNKNOWN,
            ClaimUncertainty.CONFLICTING_DECLARATIONS,
        ),
        (
            ClaimKind.CONSTANT,
            "app.py",
            "TIMEOUT",
            5,
            "if configured:\n    TIMEOUT = 5\n",
            S.UNKNOWN,
            ClaimUncertainty.CONFLICTING_DECLARATIONS,
        ),
        (
            ClaimKind.CONSTANT,
            "app.py",
            "TIMEOUT",
            5,
            "name = 5\n",
            S.UNKNOWN,
            ClaimUncertainty.MISSING_DECLARATION,
        ),
        (
            ClaimKind.CONSTANT,
            "app.py",
            "TIMEOUT",
            5,
            "TIMEOUT = (\n",
            S.UNKNOWN,
            ClaimUncertainty.INVALID_SOURCE,
        ),
        (
            ClaimKind.SIGNATURE,
            "app.py",
            "handler",
            "def handler(a: int = 1) -> str:",
            "def handler(a:int=1)->str:\n    raise Exception\n",
            S.SUPPORTED,
            None,
        ),
        (
            ClaimKind.SIGNATURE,
            "app.py",
            "Widget",
            "class Widget(Base):",
            "class Widget(Alternative):\n    pass\n",
            S.CONTRADICTED,
            None,
        ),
        (
            ClaimKind.SIGNATURE,
            "app.py",
            "handler",
            "async def handler():",
            "def handler():\n    pass\n",
            S.CONTRADICTED,
            None,
        ),
        (ClaimKind.SYMBOL_EXISTS, "app.py", "handler", True, "other = 1\n", S.CONTRADICTED, None),
        (ClaimKind.SYMBOL_EXISTS, "app.py", "handler", False, "other = 1\n", S.SUPPORTED, None),
    ],
)
def test_static_assertions(
    kind: ClaimKind,
    path: str,
    selector: str,
    expected: str | bool | int | float | None,
    text: str,
    status: ClaimStatus,
    reason: ClaimUncertainty | None,
) -> None:
    reader = FixtureSnapshots({(HEAD, path): text})
    claim = ClaimAssertion(kind=kind, path=path, selector=selector, expected=expected)
    outcome = verify_revision(reader, HEAD, path, claim)
    assert outcome.status == status and outcome.uncertainty == reason
    assert outcome.method == "DETERMINISTIC"
    ref = outcome.evidence[0]
    assert (ref.repository_id, ref.commit_sha, ref.path) == ("fixture", HEAD, path)
    assert 1 <= ref.start_line <= ref.end_line <= len(text.splitlines())
    assert ref.selector == selector


def test_temporal_rename_side_isolation_and_location() -> None:
    claim = ClaimAssertion(
        kind=ClaimKind.CONSTANT, path="modern.py", selector="MAX_SIZE", expected=10, target_line=2
    )
    reader = FixtureSnapshots(
        {(BASE, "legacy.py"): "MAX_SIZE = 10\n", (HEAD, "modern.py"): "# config\nMAX_SIZE = 20\n"}
    )
    first = compare_claim(reader, claim, "legacy.py")
    assert first == compare_claim(reader, claim, "legacy.py")
    assert first.base.claim_id == first.target.claim_id
    assert first.base.evidence[0].path == "legacy.py"
    assert first.base.evidence[0].start_line == 1
    assert first.target.evidence[0].path == "modern.py"
    assert first.target.evidence[0].start_line == 2
    assert first.transition == T.NEWLY_CONTRADICTED
    absent = compare_claim(reader, claim, "nonexistent.py")
    assert absent.base.uncertainty == ClaimUncertainty.MISSING_FILE
    assert absent.base.evidence == []
    assert absent.transition == T.CONTRADICTED_WITH_UNKNOWN_HISTORY
    invalid = compare_claim(reader, claim.model_copy(update={"target_line": 1}), "legacy.py")
    assert invalid.target.uncertainty == ClaimUncertainty.INVALID_LOCATION
    assert invalid.transition == T.CURRENT_SUPPORT_UNKNOWN
    with pytest.raises(ValueError, match="pinned revision"):
        verify_revision(reader, "c" * 40, "modern.py", claim)


def test_forged_evidence_and_credential_scope() -> None:
    reader = FixtureSnapshots({(HEAD, "app.py"): "MAX_SIZE = 10\n"})
    ref = reader.reference(HEAD, "app.py", 0, 13, EvidenceType.SOURCE)
    assert reader.validate(ref)
    for change in (
        {"start_line": 2},
        {"commit_sha": BASE},
        {"repository_id": "other"},
        {"end_offset": 300},
        {"path": "../app.py"},
    ):
        assert not reader.validate(ref.model_copy(update=change))
    with pytest.raises(InvalidSnapshotPath, match="Credential-bearing"):
        verify_revision(
            reader,
            HEAD,
            "app.py",
            ClaimAssertion(
                kind=ClaimKind.CONSTANT, path="app.py", selector="API_KEY", expected="masked"
            ),
        )


def test_renamed_symbol_is_unknown_as_a_constant_and_absent_as_a_direct_declaration() -> None:
    path = "app.py"
    reader = FixtureSnapshots({(BASE, path): "LIMIT = 5\n", (HEAD, path): "NEW_LIMIT = 5\n"})
    constant = ClaimAssertion(kind=ClaimKind.CONSTANT, path=path, selector="LIMIT", expected=5)
    report = compare_claim(reader, constant, path)
    assert report.transition == T.CURRENT_SUPPORT_UNKNOWN
    assert report.target.uncertainty == ClaimUncertainty.MISSING_DECLARATION
    exists = ClaimAssertion(
        kind=ClaimKind.SYMBOL_EXISTS, path=path, selector="LIMIT", expected=True
    )
    report = compare_claim(reader, exists, path)
    assert report.transition == T.NEWLY_CONTRADICTED
    assert report.target.evidence[0].observation == "ABSENT"


@pytest.mark.parametrize(
    "legacy", [VerificationState.INSUFFICIENT_EVIDENCE, VerificationState.NOT_APPLICABLE]
)
def test_legacy_uncertainty_maps_without_changing_wire_state(legacy: VerificationState) -> None:
    decision = ClaimVerification(
        claim_id="1" * 64,
        verification_state=legacy,
        supporting_evidence_ids=[],
        contradicting_evidence_ids=[],
        concise_reason="Evidence is unavailable.",
        missing_evidence=[],
        limitations=[],
        commit_sha=BASE,
        assessed_by="POLICY",
        citations_validated=False,
    )
    assert decision.claim_status == ClaimStatus.UNKNOWN
    assert decision.model_dump()["verification_state"] == legacy
    assert "claim_status" not in decision.model_dump()
