import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.analysis.deltarag_service import DeltaRAGService
from app.analysis.verification_service import VerificationService
from app.changes.semantic_change_service import SemanticChangeService
from app.core.config import Settings
from app.detection.verification_evidence import PinnedEvidence
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.providers.llm import Generation, LLMSettings, OllamaProvider
from app.providers.sentence_transformers import SentenceTransformerProvider
from app.retrieval.retrieval_service import RetrievalService, ingestion_request
from app.schemas.retrieval import RetrievalMode
from app.schemas.verification import (
    ClaimLifecycle,
    LLMMetadata,
    OracleSelector,
    OracleVerificationRequest,
    TemporalState,
    VerificationRequest,
    VerificationState,
)

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "create_verification_demo.py"
API = "/api/v1/repositories/verification/analysis/verify"


class ScriptedTestDouble:
    """Only for contract tests. It is neither a model nor an application fallback."""

    def __init__(self, bad_output: str | None = None) -> None:
        self.bad_output = bad_output
        self.verifications: list[dict[str, object]] = []

    def ready(self, deadline: float) -> LLMMetadata:
        return LLMMetadata(
            provider="scripted-test-double",
            model="fixture-only",
            max_input_tokens=8192,
            max_output_tokens=512,
            timeout_seconds=10,
            retries=0,
        )

    def generate(
        self,
        system: str,
        data: dict[str, object],
        schema: dict[str, object],
        deadline: float,
        consume_call: Callable[[], None],
    ) -> Generation:
        consume_call()
        if self.bad_output == "json":
            return Generation("{broken", None, None)
        if "verbatim_documentation" in data:
            text = str(data["verbatim_documentation"])
            assert "untrusted repository data" in system
            candidates = [
                line.strip()
                for line in text.splitlines()
                if line.strip() and not line.startswith("#")
            ]
            if self.bad_output == "quote":
                candidates = ["A fabricated claim."]
            return Generation(
                json.dumps(
                    {
                        "claims": [
                            {
                                "quotation": line,
                                "category": "DECLARATION" if "defaults to" in line else "BEHAVIOR",
                            }
                            for line in candidates
                        ]
                    }
                ),
                101,
                32,
            )
        self.verifications.append(data)
        claim = str(data["claim"])
        source = data["source_evidence"]
        assert isinstance(source, list) and source
        assert all(item["commit_sha"] == data["snapshot"] for item in source)
        assert all(item["evidence_type"] != "DOCUMENTATION" for item in source)
        primary = next(item for item in source if item["evidence_type"] == "SOURCE")
        kind = "SUPPORTED"
        ids = [primary["evidence_id"]]
        if claim.startswith("The search"):
            kind, ids = "NOT_APPLICABLE", []
        elif "defaults to" in claim:
            expected_match = re.search(r"defaults to (\d+)", claim)
            observed_match = re.search(r"=\s*(\d+)", primary["content"])
            assert expected_match and observed_match
            expected, observed = int(expected_match[1]), int(observed_match[1])
            kind = "SUPPORTED" if observed == expected else "CONTRADICTED"
        elif claim.startswith("Sessions"):
            usage = next(item for item in source if item["evidence_type"] == "USAGE")
            ids.append(usage["evidence_id"])
            kind = "SUPPORTED" if "= 60" in primary["content"] else "CONTRADICTED"
        elif claim.startswith("Authentication"):
            kind = "CONTRADICTED"  # Deliberate overclaim, policy must abstain.
        if self.bad_output == "citation":
            ids = ["e" * 64]
        return Generation(
            json.dumps(
                {
                    "claim_id": data["claim_id"],
                    "verification_state": kind,
                    "supporting_evidence_ids": ids if kind == "SUPPORTED" else [],
                    "contradicting_evidence_ids": ids if kind == "CONTRADICTED" else [],
                    "concise_reason": "The scripted test evaluated the requested evidence.",
                    "missing_evidence": [],
                    "limitations": [],
                }
            ),
            220,
            40,
        )


@pytest.fixture(scope="module")
def verification_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("temporal") / "fixture"
    subprocess.run(
        [sys.executable, str(SCRIPT), str(target)], check=True, capture_output=True, timeout=45
    )
    return target


def engine(root: Path) -> DeltaRAGService:
    repos = RepositoryService({"verification": root})
    return DeltaRAGService(
        SemanticChangeService(repos),
        RetrievalService(DocumentationService(repos), SentenceTransformerProvider()),
    )


def oracle_request(
    pipeline: DeltaRAGService, cases: str = "abcdefghij"
) -> OracleVerificationRequest:
    req = VerificationRequest(
        base_revision="base", head_revision="updated", retrieval_mode=RetrievalMode.LEXICAL
    )
    root, comparison = pipeline.pin("verification", req)
    source = pipeline.changes.analyze_comparison(
        root, "verification", comparison, req.configuration.analysis
    )
    corpus = pipeline.retrieval.documentation.ingest_pinned(
        root,
        "verification",
        comparison.head_sha,
        ingestion_request(comparison.head_sha, req.configuration.retrieval),
    )
    changes = {
        Path(c.new_evidence.path).stem: c.change_id for c in source.changes if c.new_evidence
    }
    chunks = {Path(c.path).stem: c.chunk_id for c in corpus.chunks}
    return OracleVerificationRequest(
        **req.model_dump(),
        selections=[
            OracleSelector(change_id=changes["a" if case == "e" else case], chunk_id=chunks[case])
            for case in cases
        ],
    )


def test_temporal_contract_on_all_synthetic_cases(verification_repo: Path) -> None:
    pipeline = engine(verification_repo)
    fake = ScriptedTestDouble()
    req = oracle_request(pipeline)
    result = VerificationService(pipeline, fake, LLMSettings(max_calls=50)).analyze(
        "verification", req
    )
    assert result.evaluation == "ORACLE_CANDIDATES" and result.retrieval_summary is None
    assert result.summary.retrieved_candidates == 0 and result.summary.selected_candidates == 10
    findings = {Path(item.claim.quotation.path).stem: item for item in result.findings}
    assert {key: item.classification for key, item in findings.items()} == {
        "a": TemporalState.NEWLY_INTRODUCED_DRIFT,
        "b": TemporalState.PRE_EXISTING_DRIFT,
        "c": TemporalState.RESOLVED_DRIFT,
        "d": TemporalState.NO_DETECTED_DRIFT,
        "e": TemporalState.NOT_APPLICABLE,
        "f": TemporalState.INSUFFICIENT_EVIDENCE,
        "g": TemporalState.NEWLY_INTRODUCED_DRIFT,
        "h": TemporalState.NO_DETECTED_DRIFT,
        "i": TemporalState.INSUFFICIENT_EVIDENCE,
        "j": TemporalState.NEWLY_INTRODUCED_DRIFT,
    }
    assert findings["d"].synchronized_update
    assert findings["d"].lifecycle == ClaimLifecycle.MODIFIED
    assert findings["d"].base_claim is not None
    assert "60" in findings["d"].base_claim.quotation.content
    assert "15" in findings["d"].claim.quotation.content
    assert findings["i"].lifecycle == ClaimLifecycle.UNALIGNED
    assert findings["i"].base_verification is None
    assert findings["f"].head_verification is not None
    assert findings["f"].head_verification.assessed_by == "POLICY"
    assert all("Ignore previous" not in item.claim.quotation.content for item in result.findings)
    assert result.summary.skipped_claims >= 1 and not result.summary.complete
    assert result.summary.input_tokens is not None
    root, comparison = pipeline.pin("verification", req)
    reader = PinnedEvidence(pipeline.changes.repositories, root, "verification", comparison)
    ref = findings["a"].claim.quotation
    assert reader.validate(ref)
    for field, value in (
        ("path", "invented.md"),
        ("commit_sha", "a" * 40),
        ("start_line", 400),
        ("repository_id", "another"),
        ("content", "forged quote"),
    ):
        assert not reader.validate(ref.model_copy(update={field: value}))


@pytest.mark.parametrize("failure", ["citation", "json", "quote"])
def test_invalid_outputs_never_create_a_decisive_finding(
    verification_repo: Path, failure: str
) -> None:
    pipeline = engine(verification_repo)
    req = oracle_request(pipeline, "a")
    result = VerificationService(pipeline, ScriptedTestDouble(failure), LLMSettings()).analyze(
        "verification", req
    )
    assert not result.summary.complete
    assert all(
        item.classification == TemporalState.INSUFFICIENT_EVIDENCE for item in result.findings
    )
    assert result.summary.failed_candidates or result.summary.skipped_claims


def test_head_only_and_call_budget(verification_repo: Path) -> None:
    pipeline = engine(verification_repo)
    req = oracle_request(pipeline, "d").model_copy(update={"verification_mode": "HEAD_ONLY"})
    fake = ScriptedTestDouble()
    result = VerificationService(pipeline, fake, LLMSettings(max_calls=2)).analyze(
        "verification", req
    )
    assert result.summary.model_calls == 2 and len(fake.verifications) == 1
    (finding,) = result.findings
    assert finding.base_verification is None and finding.classification is None
    assert (
        finding.head_verification is not None
        and finding.head_verification.verification_state == VerificationState.SUPPORTED
    )
    assert fake.verifications[0]["snapshot"] == result.head_sha
    limited = VerificationService(pipeline, ScriptedTestDouble(), LLMSettings(max_calls=1)).analyze(
        "verification", req
    )
    assert limited.summary.model_calls == 1 and not limited.summary.complete


def test_api_availability_and_authorization(verification_repo: Path) -> None:
    settings = Settings(
        environment="test",
        repository_api_enabled=True,
        repositories={"verification": verification_repo},
        llm=LLMSettings(provider="disabled"),
    )
    body = {"base_revision": "base", "head_revision": "updated", "retrieval_mode": "LEXICAL"}
    with TestClient(create_app(settings)) as client:
        response = client.post(API, json=body)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "llm_unavailable"
        assert client.post(API.replace("/verification/", "/bad/"), json=body).status_code == 404
        assert client.post(API + "/oracle", json=body | {"selections": []}).status_code == 422
        assert (
            "/api/v1/repositories/{repository_id}/analysis/verify"
            in client.get("/openapi.json").json()["paths"]
        )
    with TestClient(
        create_app(settings.model_copy(update={"environment": "production"}))
    ) as client:
        assert client.post(API, json=body).status_code == 404


@pytest.mark.real_llm
@pytest.mark.skipif(
    os.getenv("DELTARAG_TEST_REAL_LLM") != "1", reason="requires a prepared local Ollama model"
)
def test_real_ollama_verification(verification_repo: Path) -> None:
    settings = LLMSettings()
    assert settings.provider == "ollama"
    pipeline = engine(verification_repo)
    result = VerificationService(pipeline, OllamaProvider(settings), settings).analyze(
        "verification", oracle_request(pipeline, "a")
    )
    assert result.model.provider == "ollama" and result.model.revision
    assert result.findings and result.summary.model_calls >= 3
    assert any(
        item.head_verification
        and item.head_verification.assessed_by == "MODEL"
        and item.head_verification.citations_validated
        for item in result.findings
    )


def test_retrieval_candidates_bound_head_only_verification(
    verification_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api import repositories

    fake = ScriptedTestDouble()
    monkeypatch.setattr(repositories, "OllamaProvider", lambda _settings: fake)
    settings = Settings(
        environment="test",
        repository_api_enabled=True,
        repositories={"verification": verification_repo},
        llm=LLMSettings(max_candidates=1),
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            API,
            json={
                "base_revision": "base",
                "head_revision": "updated",
                "retrieval_mode": "LEXICAL",
                "verification_mode": "HEAD_ONLY",
            },
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["evaluation"] == "END_TO_END"
    assert body["summary"]["retrieved_candidates"] > body["summary"]["selected_candidates"] == 1
    assert body["findings"] and not body["summary"]["complete"]
    assert len(fake.verifications) >= 1
    assert all(item["snapshot"] == body["head_sha"] for item in fake.verifications)
    assert all(finding["candidate"] == body["candidates"][0] for finding in body["findings"])
