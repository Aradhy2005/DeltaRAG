from collections.abc import Sequence
from math import inf, log, nan

import pytest

from app.providers.embeddings import EmbeddingFailure
from app.retrieval.bm25 import BM25Index
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.retrieval_service import rank_chunks
from app.retrieval.semantic_search import (
    EmbeddedPart,
    build_semantic_index,
    semantic_scores,
    unit_vector,
)
from app.retrieval.tokenizer import tokenize
from app.schemas.documentation import DocumentationChunk
from app.schemas.retrieval import EmbeddingModelInfo, EmbeddingSpan, RetrievalConfiguration


class TestEmbeddingModel:
    """Deterministic test double for testing limits and cosine without model files."""

    __test__ = False
    info = EmbeddingModelInfo(
        model_id="test-double",
        revision="test",
        library_version="test",
        transformers_version="test",
        torch_version="test",
        dimensions=2,
        max_input_tokens=6,
        max_concurrent_inferences=1,
        device="test",
    )

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    def token_count(self, text: str) -> int:
        return len(text) + 2

    def encode_query(self, text: str) -> Sequence[float]:
        return (1.0, 0.0)

    def encode_documents(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        self.batches.append(list(texts))
        return [(1.0, 1.0) if "a" in text else (0.0, 1.0) for text in texts]


def chunk(identifier: str, text: str, path: str = "docs/a.md") -> DocumentationChunk:
    return DocumentationChunk(
        chunk_id=identifier,
        repository_id="demo",
        commit_sha="a" * 40,
        location_id=identifier,
        path=path,
        heading=None,
        heading_path=(),
        start_line=1,
        end_line=1,
        start_offset=0,
        end_offset=len(text),
        source_content=text,
        content_hash="hash",
        ordinal=1,
        retrieval_text=text,
        continuation=False,
    )


def test_technical_tokens_preserve_whole_and_split_forms() -> None:
    assert tokenize("TOKEN_EXPIRY_MINUTES HTTPServer.timeout src\\auth.py 15 CaféCafe\u0301") == [
        "token_expiry_minutes",
        "token",
        "expiry",
        "minutes",
        "httpserver.timeout",
        "httpserver",
        "http",
        "server",
        "timeout",
        "src/auth.py",
        "src",
        "auth",
        "py",
        "15",
        "cafécafé",
        "café",
    ]
    assert tokenize("pkg::method TokenExpiry 2.5") == [
        "pkg::method",
        "pkg",
        "method",
        "tokenexpiry",
        "token",
        "expiry",
        "2.5",
        "2",
        "5",
    ]


def test_bm25_scores_idf_and_length_normalization_by_hand() -> None:
    index = BM25Index({"a": "auth auth token", "b": "auth", "c": "build guide"})
    scores = index.search("auth auth missing", k1=1.5, b=0.75)
    idf = log(1 + 1.5 / 2.5)
    assert scores == pytest.approx(
        {
            "a": idf * 5 / (2 + 1.5 * (0.25 + 0.75 * 1.5)),
            "b": idf * 2.5 / (1 + 1.5 * (0.25 + 0.75 * 0.5)),
        }
    )
    assert scores["b"] > scores["a"]
    assert index.search("auth", k1=1.5, b=0)["a"] > index.search("auth", k1=1.5, b=0)["b"]


@pytest.mark.parametrize("query", ["", "???", "unmatched"])
def test_empty_or_unmatched_terms_produce_no_padding(query: str) -> None:
    assert BM25Index({"a": "auth"}).search(query, k1=1.5, b=0.75) == {}
    assert BM25Index({}).search(query, k1=1.5, b=0.75) == {}
    assert BM25Index({"a": ""}).search(query, k1=1.5, b=0.75) == {}


def test_rank_tie_breaking_and_rrf() -> None:
    chunks = {"a": chunk("a", "x", "z.md"), "b": chunk("b", "x"), "c": chunk("c", "x")}
    assert rank_chunks({"a": 1, "c": 1, "b": 1}, chunks, 2) == ["b", "c"]
    scores = reciprocal_rank_fusion([["a", "b", "a", "c"], ["b", "c"]], 60)
    assert scores == pytest.approx({"a": 1 / 61, "b": 1 / 62 + 1 / 61, "c": 1 / 63 + 1 / 62})
    assert rank_chunks(scores, chunks, 3) == ["b", "c", "a"]


@pytest.mark.parametrize("vector", [(0.0, 0.0), (1.0,), (inf, 1.0), (1.0, nan)])
def test_invalid_vectors_are_rejected(vector: tuple[float, ...]) -> None:
    with pytest.raises(EmbeddingFailure):
        unit_vector(vector, 2)


def test_cosine_and_maximum_parent_score() -> None:
    first = EmbeddingSpan(start=0, end=2, token_count=4)
    second = EmbeddingSpan(start=2, end=4, token_count=4)
    entries = [
        EmbeddedPart("a", first, unit_vector((1, 1), 2)),
        EmbeddedPart("a", second, unit_vector((3, 0), 2)),
        EmbeddedPart("b", first, unit_vector((-1, 0), 2)),
    ]
    scores = semantic_scores(entries, (2, 0), 2)
    assert scores == {"a": (1, second), "b": (-1, first)}
    assert unit_vector((1e308, 1e308), 2) == pytest.approx((2**-0.5, 2**-0.5))


def test_subdivision_preserves_all_text_and_respects_batches_and_budget() -> None:
    model = TestEmbeddingModel()
    parent = chunk("a", "a b c d efg")
    other = chunk("b", "xyz")
    config = RetrievalConfiguration(batch_size=2, max_subdivisions=4, max_embedding_chars=12)
    accepted, index = build_semantic_index([parent, other], model, config)
    assert accepted == [parent]
    assert len(index) >= 3
    assert "".join(text for batch in model.batches for text in batch) == parent.retrieval_text
    assert max(map(len, model.batches)) == 2
    assert all(
        part.span.token_count <= model.info.max_input_tokens and part.chunk_id == parent.chunk_id
        for part in index
    )
    model.batches.clear()
    accepted, index = build_semantic_index(
        [parent], model, RetrievalConfiguration(max_subdivisions=1)
    )
    assert not accepted and not index and not model.batches
