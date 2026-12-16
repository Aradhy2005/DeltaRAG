import json
from collections.abc import Callable
from time import monotonic

import pytest
from pydantic import ValidationError

from app.detection.contradiction_verifier import classify
from app.providers.llm import LLMFailure, LLMLimit, LLMSettings, LLMTimeout, OllamaProvider
from app.schemas.verification import ClaimLifecycle, ModelDecision, TemporalState, VerificationState

S = VerificationState
T = TemporalState


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (S.SUPPORTED, S.SUPPORTED, T.NO_DETECTED_DRIFT),
        (S.SUPPORTED, S.CONTRADICTED, T.NEWLY_INTRODUCED_DRIFT),
        (S.SUPPORTED, S.INSUFFICIENT_EVIDENCE, T.INSUFFICIENT_EVIDENCE),
        (S.SUPPORTED, S.NOT_APPLICABLE, T.INSUFFICIENT_EVIDENCE),
        (S.CONTRADICTED, S.SUPPORTED, T.RESOLVED_DRIFT),
        (S.CONTRADICTED, S.CONTRADICTED, T.PRE_EXISTING_DRIFT),
        (S.CONTRADICTED, S.INSUFFICIENT_EVIDENCE, T.INSUFFICIENT_EVIDENCE),
        (S.CONTRADICTED, S.NOT_APPLICABLE, T.INSUFFICIENT_EVIDENCE),
        (S.INSUFFICIENT_EVIDENCE, S.SUPPORTED, T.INSUFFICIENT_EVIDENCE),
        (S.INSUFFICIENT_EVIDENCE, S.CONTRADICTED, T.INSUFFICIENT_EVIDENCE),
        (S.INSUFFICIENT_EVIDENCE, S.INSUFFICIENT_EVIDENCE, T.INSUFFICIENT_EVIDENCE),
        (S.INSUFFICIENT_EVIDENCE, S.NOT_APPLICABLE, T.INSUFFICIENT_EVIDENCE),
        (S.NOT_APPLICABLE, S.SUPPORTED, T.INSUFFICIENT_EVIDENCE),
        (S.NOT_APPLICABLE, S.CONTRADICTED, T.INSUFFICIENT_EVIDENCE),
        (S.NOT_APPLICABLE, S.INSUFFICIENT_EVIDENCE, T.INSUFFICIENT_EVIDENCE),
        (S.NOT_APPLICABLE, S.NOT_APPLICABLE, T.NOT_APPLICABLE),
    ],
)
def test_unchanged_claim_matrix(
    before: VerificationState, after: VerificationState, expected: TemporalState
) -> None:
    assert classify(ClaimLifecycle.UNCHANGED, before, after) == (expected, False)


def test_modified_added_removed_and_ambiguous_lifecycle() -> None:
    assert classify(ClaimLifecycle.MODIFIED, S.SUPPORTED, S.SUPPORTED) == (
        T.NO_DETECTED_DRIFT,
        True,
    )
    for lifecycle in (
        ClaimLifecycle.MODIFIED,
        ClaimLifecycle.ADDED,
        ClaimLifecycle.REMOVED,
        ClaimLifecycle.UNALIGNED,
    ):
        assert classify(lifecycle, S.SUPPORTED, S.CONTRADICTED) == (T.INSUFFICIENT_EVIDENCE, False)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:11434",
        "http://127.0.0.1.evil.example:11434",
        "http://127.0.0.1:11434/redirect",
        "http://name@127.0.0.1:11434",
        "https://api.example.test",
        "http://10.0.0.1:11434",
        "http://127.0.0.1?url=x",
    ],
)
def test_provider_rejects_non_literal_loopback_origin(endpoint: str) -> None:
    with pytest.raises(ValidationError):
        LLMSettings(provider="ollama", model="sample:1b", endpoint=endpoint)
    with pytest.raises(ValidationError):
        LLMSettings(allow_external=True)


def test_output_contract_rejects_invalid_state_and_fabricated_location() -> None:
    value = {
        "claim_id": "a" * 64,
        "verification_state": "SUPPORTED",
        "supporting_evidence_ids": ["b" * 64],
        "contradicting_evidence_ids": [],
        "concise_reason": "A source excerpt supports the claim.",
        "missing_evidence": [],
        "limitations": [],
    }
    assert ModelDecision.model_validate_json(json.dumps(value)).verification_state == S.SUPPORTED
    for extras in ({"verification_state": "LIKELY"}, {"file_path": "invented.py"}, {"line": 600}):
        with pytest.raises(ValidationError):
            ModelDecision.model_validate_json(json.dumps(value | extras))


def test_timeout_retries_are_bounded_and_charge_each_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = OllamaProvider(LLMSettings(provider="ollama", model="sample:1b", retries=2))
    consumed = []

    def timeout(*args: object) -> dict[str, object]:
        raise TimeoutError

    monkeypatch.setattr(provider, "_request", timeout)
    with pytest.raises(LLMTimeout):
        provider.generate("system", {}, {}, monotonic() + 2, lambda: consumed.append(True))
    assert consumed == [True, True, True]


def test_transport_limits_truncation_and_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = OllamaProvider(
        LLMSettings(
            provider="ollama", model="sample:1b", max_input_tokens=1024, max_output_tokens=64
        )
    )
    reply: dict[str, object] = {
        "model": "sample:1b",
        "done": True,
        "done_reason": "stop",
        "message": {"content": "{}"},
        "prompt_eval_count": 101,
        "eval_count": 9,
    }
    calls = []

    def request(path: str, body: bytes, deadline: float, max_bytes: int) -> dict[str, object]:
        assert path == "/api/chat"
        payload = json.loads(body)
        assert "tools" not in payload and payload["stream"] is False
        assert payload["options"]["num_predict"] == 64
        return reply

    def generate(data: dict[str, object], consume: Callable[[], None]) -> None:
        provider.generate("system", data, {}, monotonic() + 2, consume)

    monkeypatch.setattr(provider, "_request", request)
    result = provider.generate("system", {}, {}, monotonic() + 2, lambda: calls.append(True))
    assert (result.input_tokens, result.output_tokens) == (101, 9)
    with pytest.raises(LLMLimit):
        generate({"content": "x" * 1100}, lambda: calls.append(True))
    assert len(calls) == 1
    reply["eval_count"] = 65
    with pytest.raises(LLMLimit):
        generate({}, lambda: calls.append(True))
    reply["done_reason"] = "length"
    with pytest.raises(LLMFailure):
        generate({}, lambda: calls.append(True))
