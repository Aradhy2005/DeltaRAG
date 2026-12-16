import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.analysis.deltarag_service import DeltaRAGService, add_associations
from app.changes.semantic_change_service import SemanticChangeService
from app.core.config import Settings
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.providers.embeddings import EmbeddingSession
from app.providers.sentence_transformers import SentenceTransformerProvider
from app.retrieval.retrieval_service import RetrievalService
from app.schemas.deltarag import ChangeCandidate, DeltaRAGAnalysisRequest
from app.schemas.documentation import (
    DocumentationChunk,
    DocumentationIngestionRequest,
    DocumentationIngestionResult,
)
from app.schemas.retrieval import EmbeddingModelInfo, RetrievalHit, RetrievalMode

ENDPOINT = "/api/v1/repositories/demo/analysis/deltarag"
BODY = {"base_revision": "base", "head_revision": "updated", "retrieval_mode": "LEXICAL"}


class CountingDocumentation(DocumentationService):
    calls = 0

    def ingest_pinned(
        self, root: Path, repository_id: str, sha: str, request: DocumentationIngestionRequest
    ) -> DocumentationIngestionResult:
        self.calls += 1
        return super().ingest_pinned(root, repository_id, sha, request)


class CountingModel:
    """Offline test double for verifying index reuse and invocation budgets."""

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

    def __init__(self) -> None:
        self.document_calls = 0
        self.query_calls = 0

    def token_count(self, text: str) -> int:
        return len(text.split()) + 2

    def encode_query(self, text: str) -> Sequence[float]:
        self.query_calls += 1
        return [1, 0]

    def encode_documents(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        self.document_calls += 1
        return [[1, 0] for _ in texts]


class CountingProvider:
    def __init__(self) -> None:
        self.model = CountingModel()
        self.calls = 0

    @contextmanager
    def session(self) -> Iterator[EmbeddingSession]:
        self.calls += 1
        yield EmbeddingSession(self.model, False, 0)


def test_one_pinned_corpus_and_many_to_many_associations(demo: Path) -> None:
    repositories = RepositoryService({"demo": demo, "other": demo})
    docs = CountingDocumentation(repositories)
    provider = CountingProvider()
    service = DeltaRAGService(SemanticChangeService(repositories), RetrievalService(docs, provider))
    request = DeltaRAGAnalysisRequest(base_revision="base", head_revision="updated", top_k=2)
    result = service.analyze("demo", request)
    assert result.summary.structured_changes == 6
    assert docs.calls == provider.calls == provider.model.document_calls == 1
    assert provider.model.query_calls == result.summary.queried_changes == 6
    assert len(result.documents) == 2 and len(result.candidates) == 12
    assert len({(c.change_id, c.chunk_id) for c in result.candidates}) == 12
    paths = {d.path for d in result.documents}
    assert paths == {"docs/authentication.md", "docs/release notes.md"}
    change = next(c for c in result.changes if c.symbol == "TOKEN_EXPIRY_MINUTES")
    assert change.old_evidence is not None and change.new_evidence is not None
    assert change.old_evidence.excerpt == "TOKEN_EXPIRY_MINUTES = 60"
    assert change.new_evidence.excerpt == "TOKEN_EXPIRY_MINUTES = 15"

    # A second representation for the same change cannot create duplicate links.
    matching = [c for c in result.candidates if c.change_id == change.change_id]
    query = next(q for q in result.queries if q.change_id == change.change_id)
    items: dict[tuple[str, str], ChangeCandidate] = {}
    chunks: dict[str, DocumentationChunk] = {}
    hit = RetrievalHit.model_validate(result.documents[0].model_dump() | {"rank": 1})
    assert add_associations(items, chunks, change, query, [hit, hit], 1)
    assert add_associations(
        items, chunks, change, query.model_copy(update={"query_id": "alternate"}), [hit], 1
    )
    assert len(items) == len(chunks) == 1
    assert next(iter(items.values())).query_ids == [matching[0].query_ids[0], "alternate"]

    alternate = service.analyze("other", request)
    assert alternate.corpus_id != result.corpus_id
    assert {d.chunk_id for d in alternate.documents}.isdisjoint(
        {d.chunk_id for d in result.documents}
    )


def test_api_pins_commits_and_limits_response_without_dangling_references(demo: Path) -> None:
    settings = Settings(
        environment="test", repository_api_enabled=True, repositories={"demo": demo}
    )
    target = demo / "docs" / "authentication.md"
    historical = "TOKEN_EXPIRY_MINUTES is a committed documentation reference.\n"
    target.write_text(historical, encoding="utf-8", newline="\n")
    git(demo, "add", ".")
    git(demo, "commit", "-m", "Add an explicit lexical reference to the pinned docs")
    pin = git(demo, "rev-parse", "HEAD")
    target.write_text("future token expiry sentinel\n", encoding="utf-8")
    git(demo, "add", ".")
    git(demo, "commit", "-m", "Introduce future docs")
    target.write_text("dirty token expiry sentinel\n", encoding="utf-8")
    with TestClient(create_app(settings)) as client:
        request = {**BODY, "head_revision": pin}
        response = client.post(ENDPOINT, json=request)
        assert response.status_code == 200 and "sentinel" not in response.text
        result = response.json()
        assert result["head_sha"] == pin and any(
            d["commit_sha"] == pin and d["source_content"] == historical
            for d in result["documents"]
        )
        cfg = {"max_response_bytes": 4096, "max_queries": 1, "max_associations": 1}
        limited = client.post(ENDPOINT, json={**request, "configuration": cfg})
        assert limited.status_code == 200 and len(limited.content) <= 4096
        body = limited.json()
        assert (
            not body["summary"]["queries_complete"]
            and body["summary"]["candidate_associations"] <= 1
        )
        assert not body["preview_complete"]
        assert {c["change_id"] for c in body["candidates"]} <= {
            c["change_id"] for c in body["changes"]
        }
        assert {q for c in body["candidates"] for q in c["query_ids"]} <= {
            q["query_id"] for q in body["queries"]
        }
        assert {c["chunk_id"] for c in body["candidates"]} <= {
            d["chunk_id"] for d in body["documents"]
        }
        assert client.post(ENDPOINT, json={**request, "query": "manual"}).status_code == 422
        assert client.post(ENDPOINT.replace("/demo/", "/unknown/"), json=request).status_code == 404
    with TestClient(
        create_app(settings.model_copy(update={"environment": "production"}))
    ) as client:
        assert client.post(ENDPOINT, json=BODY).status_code == 404


def test_upstream_unsupported_source_and_missing_model(
    demo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api import repositories

    def provider(*, concurrency: int) -> SentenceTransformerProvider:
        return SentenceTransformerProvider(cache=tmp_path / "missing", concurrency=concurrency)

    monkeypatch.setattr(repositories, "SentenceTransformerProvider", provider)
    (demo / "src" / "unhandled.js").write_text("const size = 10;\n", encoding="utf-8")
    git(demo, "add", ".")
    git(demo, "commit", "-m", "Add unsupported source")
    settings = Settings(
        environment="test", repository_api_enabled=True, repositories={"demo": demo}
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(ENDPOINT, json={**BODY, "head_revision": "HEAD"})
        assert response.status_code == 200
        result = response.json()
        assert not result["summary"]["source_complete"]
        assert any(
            issue["code"] == "UNSUPPORTED_LANGUAGE"
            for file in result["file_analysis"]
            for issue in file["issues"]
        )
        missing = client.post(ENDPOINT, json={**BODY, "retrieval_mode": "HYBRID"})
        assert (
            missing.status_code == 503
            and missing.json()["error"]["code"] == "embedding_unavailable"
        )


@pytest.mark.real_model
@pytest.mark.skipif(os.getenv("DELTARAG_TEST_REAL_MODEL") != "1", reason="requires prepared MiniLM")
def test_real_semantic_and_hybrid_generated_queries(demo: Path) -> None:
    settings = Settings(
        environment="test", repository_api_enabled=True, repositories={"demo": demo}
    )
    with TestClient(create_app(settings)) as client:
        first = client.post(
            ENDPOINT,
            json={**BODY, "query_strategy": "UNSTRUCTURED_DELTA", "retrieval_mode": "SEMANTIC"},
        )
        assert first.status_code == 200, first.text
        semantic = first.json()
        assert semantic["model"]["dimensions"] == 384
        assert semantic["queries"] and all(q["model_tokens"] <= 256 for q in semantic["queries"])
        assert all(c["semantic_score"] is not None for c in semantic["candidates"])
        second = client.post(ENDPOINT, json={**BODY, "retrieval_mode": RetrievalMode.HYBRID})
        assert second.status_code == 200, second.text
        hybrid = second.json()
        assert hybrid["corpus_id"] == semantic["corpus_id"]
        assert hybrid["summary"]["model_was_loaded"]
        assert hybrid["candidates"] and all(c["rrf_score"] > 0 for c in hybrid["candidates"])
