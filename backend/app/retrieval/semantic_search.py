from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, hypot, isfinite

from app.providers.embeddings import EmbeddingFailure, EmbeddingModel
from app.schemas.documentation import DocumentationChunk
from app.schemas.retrieval import EmbeddingSpan, RetrievalConfiguration


@dataclass(frozen=True)
class EmbeddedPart:
    chunk_id: str
    span: EmbeddingSpan
    vector: tuple[float, ...]


def unit_vector(vector: Sequence[float], dimensions: int) -> tuple[float, ...]:
    if not dimensions or len(vector) != dimensions or not all(map(isfinite, vector)):
        raise EmbeddingFailure("The embedding model returned an invalid vector")
    # Scale first so a finite input remains normalizable near the float limits.
    scale = max(map(abs, vector))
    if not scale:
        raise EmbeddingFailure("The embedding model returned a zero vector")
    scaled = tuple(value / scale for value in vector)
    norm = hypot(*scaled)
    return tuple(value / norm for value in scaled)


def split_input(text: str, model: EmbeddingModel, max_parts: int) -> list[EmbeddingSpan] | None:
    """Partition the exact retrieval text, including its metadata prefix."""
    pending = [(0, len(text))]
    spans: list[EmbeddingSpan] = []
    while pending:
        if len(pending) + len(spans) > max_parts:
            return None
        start, end = pending.pop()
        count = model.token_count(text[start:end])
        if count <= model.info.max_input_tokens:
            spans.append(EmbeddingSpan(start=start, end=end, token_count=count))
            continue
        if end - start < 2:
            return None
        middle = (start + end) // 2
        # A nearby whitespace boundary keeps more words intact. The hard cut
        # also handles long tokens with no internal whitespace.
        boundary = text.rfind(" ", (start + middle) // 2, middle)
        cut = boundary + 1 if boundary >= start else middle
        pending.extend(((cut, end), (start, cut)))
    return spans


def build_semantic_index(
    chunks: Sequence[DocumentationChunk],
    model: EmbeddingModel,
    config: RetrievalConfiguration,
) -> tuple[list[DocumentationChunk], list[EmbeddedPart]]:
    accepted = []
    spans: list[tuple[DocumentationChunk, EmbeddingSpan]] = []
    remaining = config.max_embedding_chars
    for chunk in chunks:
        if len(chunk.retrieval_text) > remaining:
            break
        parts = split_input(chunk.retrieval_text, model, config.max_subdivisions - len(spans))
        if parts is None:
            break
        accepted.append(chunk)
        spans.extend((chunk, part) for part in parts)
        remaining -= len(chunk.retrieval_text)

    vectors: list[EmbeddedPart] = []
    for start in range(0, len(spans), config.batch_size):
        batch = spans[start : start + config.batch_size]
        embeddings = model.encode_documents(
            [chunk.retrieval_text[part.start : part.end] for chunk, part in batch]
        )
        if len(embeddings) != len(batch):
            raise EmbeddingFailure("The embedding model returned an invalid batch size")
        vectors.extend(
            EmbeddedPart(chunk.chunk_id, part, unit_vector(vector, model.info.dimensions))
            for (chunk, part), vector in zip(batch, embeddings, strict=True)
        )
    return accepted, vectors


def semantic_scores(
    index: Sequence[EmbeddedPart], query_vector: Sequence[float], dimensions: int
) -> dict[str, tuple[float, EmbeddingSpan]]:
    query = unit_vector(query_vector, dimensions)
    best: dict[str, tuple[float, EmbeddingSpan]] = {}
    for part in index:
        dot = fsum(a * b for a, b in zip(query, part.vector, strict=True))
        cosine = min(1.0, max(-1.0, dot))
        if part.chunk_id not in best or cosine > best[part.chunk_id][0]:
            best[part.chunk_id] = cosine, part.span
    return best
