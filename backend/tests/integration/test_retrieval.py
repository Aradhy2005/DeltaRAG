import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.providers.embeddings import EmbeddingBusy, EmbeddingInputError, EmbeddingSession
from app.providers.sentence_transformers import (
    MODEL_ID,
    MODEL_REVISION,
    SentenceTransformerProvider,
)
from app.retrieval.retrieval_service import RetrievalService
from app.schemas.retrieval import (
    EmbeddingModelInfo,
    RetrievalConfiguration,
    RetrievalMode,
    RetrievalRequest,
)

ENDPOINT = "/api/v1/repositories/demo/retrieval/search"
QUERY = "Authentication token expiration duration changed from 60 to 15 minutes"


class FixedModel:
    """Small offline test double used only to exercise the provider boundary."""

    info = EmbeddingModelInfo(
        model_id="test-double",
        revision="test",
        library_version="test",
        transformers_version="test",
        torch_version="test",
        dimensions=2,
        max_input_tokens=100,
        max_concurrent_inferences=1,
        device="test",
    )

    def token_count(self, text: str) -> int:
        return len(text.split()) + 2

    def encode_query(self, text: str) -> tuple[float, float]:
        return (1, 0)

    def encode_documents(self, texts: Sequence[str]) -> list[tuple[float, float]]:
        return [(1, 0) if "authentication" in text.lower() else (0, 1) for text in texts]


class FixedProvider:
    @contextmanager
    def session(self) -> Iterator[EmbeddingSession]:
        yield EmbeddingSession(FixedModel(), False, 0)


def client(demo: Path, *, enabled: bool = True) -> TestClient:
    return TestClient(
        create_app(
            Settings(
                environment="test", repository_api_enabled=enabled, repositories={"demo": demo}
            )
        )
    )


def test_lexical_api_authorization_validation_and_exact_historical_evidence(demo: Path) -> None:
    pinned = git(demo, "rev-parse", "updated")
    (demo / "docs" / "authentication.md").write_text("uncommitted\n", encoding="utf-8")
    with client(demo) as http:
        request = {"revision": pinned, "query": "authentication tokens"}
        response = http.post(ENDPOINT, json=request)
        assert response.status_code == 200
        result = response.json()
        assert result["preview_complete"] and result["summary"]["complete"]
        assert result["commit_sha"] == pinned and result["model"] is None
        hit = result["hits"][0]
        assert hit["repository_id"] == "demo" and hit["commit_sha"] == pinned
        assert hit["lexical_score"] > 0 and hit["lexical_rank"] == 1
        assert hit["source_content"].strip() == git(demo, "show", f"{pinned}:{hit['path']}")
        assert hit["start_line"] == 1 and hit["content_hash"] and hit["chunk_id"]
        assert http.post(ENDPOINT.replace("/demo/", "/missing/"), json=request).status_code == 404
        assert http.post(ENDPOINT, json={**request, "query": "  "}).status_code == 422
        assert (
            http.post(ENDPOINT, json={**request, "model_url": "https://example.org"}).status_code
            == 422
        )
        assert (
            http.post(ENDPOINT, json={**request, "query": "nonexistentterm"}).json()["hits"] == []
        )
        assert (
            ENDPOINT.replace("/demo/", "/{repository_id}/")
            in http.get("/openapi.json").json()["paths"]
        )
    with client(demo, enabled=False) as http:
        assert http.post(ENDPOINT, json=request).status_code == 404


def test_hybrid_dedupe_limits_and_version_isolation(demo: Path) -> None:
    service = RetrievalService(
        DocumentationService(RepositoryService({"demo": demo, "another": demo})), FixedProvider()
    )
    request = RetrievalRequest(
        revision="updated", query="authentication", mode=RetrievalMode.HYBRID
    )
    head = service.search("demo", request)
    base = service.search("demo", request.model_copy(update={"revision": "base"}))
    other = service.search("another", request)
    assert len({head.corpus_id, base.corpus_id, other.corpus_id}) == 3
    assert not ({h.chunk_id for h in head.hits} & {h.chunk_id for h in other.hits})
    assert head.hits[0].lexical_rank == head.hits[0].semantic_rank == head.hits[0].rrf_rank == 1
    assert head.hits[0].rrf_score == pytest.approx(2 / 61)
    assert len(head.hits) == len({hit.chunk_id for hit in head.hits})
    assert head.hits[0].best_embedding_span is not None
    config = RetrievalConfiguration(max_chunks=1, max_embedding_chars=1)
    partial = service.search("demo", request.model_copy(update={"configuration": config}))
    assert partial.summary.ingestion_complete and not partial.summary.indexing_complete
    assert partial.summary.corpus_size == 0 and partial.hits == []
    with pytest.raises(EmbeddingInputError, match="at most 100"):
        service.search("demo", request.model_copy(update={"query": "token " * 100}))


def test_incomplete_ingestion_and_response_preview_are_separate(demo: Path) -> None:
    (demo / "docs" / "long.md").write_text("authentication " * 500, encoding="utf-8")
    git(demo, "add", ".")
    git(demo, "commit", "-m", "Add a long document")
    with client(demo) as http:
        request = {"revision": "HEAD", "query": "authentication"}
        partial = http.post(
            ENDPOINT, json={**request, "configuration": {"ingestion": {"max_documents": 1}}}
        ).json()
        assert not partial["summary"]["complete"] and not partial["summary"]["ingestion_complete"]
        assert partial["preview_complete"]
        response = http.post(
            ENDPOINT, json={**request, "configuration": {"max_response_bytes": 4096}}
        )
        result = response.json()
        assert response.status_code == 200 and len(response.content) <= 4096
        assert result["summary"]["complete"] and not result["preview_complete"]


def test_model_unavailable_has_no_lexical_fallback(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api import repositories

    def unavailable(*, concurrency: int) -> SentenceTransformerProvider:
        return SentenceTransformerProvider(cache=tmp_path / "missing", concurrency=concurrency)

    monkeypatch.setattr(repositories, "SentenceTransformerProvider", unavailable)
    with client(demo) as http:
        for mode in ("SEMANTIC", "HYBRID"):
            response = http.post(
                ENDPOINT, json={"revision": "updated", "query": "token", "mode": mode}
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "embedding_unavailable"
            assert str(tmp_path) not in response.text
        assert (
            http.post(ENDPOINT, json={"revision": "updated", "query": "token"}).status_code == 200
        )


def test_provider_rejects_a_busy_session_without_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.providers import sentence_transformers

    monkeypatch.setattr(sentence_transformers, "MiniLMModel", lambda *_: FixedModel())
    provider = SentenceTransformerProvider()
    with provider.session() as first:
        assert not first.was_loaded
        with pytest.raises(EmbeddingBusy), provider.session():
            pytest.fail("Acquired a second slot")
    with provider.session() as second:
        assert second.was_loaded and second.model is first.model


@pytest.mark.real_model
def test_prepared_real_model_search(demo: Path) -> None:
    if os.getenv("DELTARAG_TEST_REAL_MODEL") != "1":
        pytest.skip("Set DELTARAG_TEST_REAL_MODEL=1 after explicitly preparing the pinned model")
    (demo / "docs" / "long.md").write_text("token " * 300 + "\n", encoding="utf-8")
    git(demo, "add", ".")
    git(demo, "commit", "-m", "Exercise the real tokenizer partition")
    with client(demo) as http:
        body = {"revision": "HEAD", "query": QUERY, "mode": "SEMANTIC"}
        response = http.post(ENDPOINT, json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        assert (
            result["model"]["model_id"] == MODEL_ID
            and result["model"]["revision"] == MODEL_REVISION
        )
        assert result["model"]["dimensions"] == 384 and result["model"]["max_input_tokens"] == 256
        assert result["summary"]["embedding_subdivisions"] > result["summary"]["corpus_size"]
        assert all(-1 <= item["semantic_score"] <= 1 for item in result["hits"])
        hybrid = http.post(ENDPOINT, json={**body, "mode": "HYBRID"}).json()
        assert hybrid["summary"]["model_was_loaded"] and hybrid["hits"][0]["rrf_rank"] == 1
        too_long = http.post(ENDPOINT, json={**body, "query": "token " * 300})
        assert too_long.status_code == 422
        assert too_long.json()["error"]["code"] == "embedding_input_error"
