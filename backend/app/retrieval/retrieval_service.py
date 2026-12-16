import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from hashlib import sha256
from time import perf_counter

from app.ingestion.documentation_service import DocumentationService
from app.providers.embeddings import EmbeddingInputError, EmbeddingProvider, EmbeddingSession
from app.retrieval.bm25 import BM25Index
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.semantic_search import EmbeddedPart, build_semantic_index, semantic_scores
from app.schemas.documentation import (
    DocumentationChunk,
    DocumentationIngestionRequest,
    DocumentationIngestionResult,
)
from app.schemas.retrieval import (
    EmbeddingSpan,
    RetrievalConfiguration,
    RetrievalHit,
    RetrievalMode,
    RetrievalRequest,
    RetrievalResult,
    RetrievalSummary,
)


def ingestion_request(
    revision: str, config: RetrievalConfiguration
) -> DocumentationIngestionRequest:
    return DocumentationIngestionRequest(
        revision=revision,
        strategy=config.strategy,
        chunking=config.chunking,
        limits=config.ingestion,
        excluded_directories=config.excluded_directories,
    )


def rank_chunks(
    scores: Mapping[str, float], chunks: Mapping[str, DocumentationChunk], depth: int
) -> list[str]:
    return sorted(
        scores,
        key=lambda key: (-scores[key], chunks[key].path, chunks[key].start_offset, key),
    )[:depth]


class PreparedCorpus:
    """One request's pinned index, used within the lifetime of its embedding session."""

    def __init__(
        self,
        repository_id: str,
        ingestion: DocumentationIngestionResult,
        mode: RetrievalMode,
        config: RetrievalConfiguration,
        session: EmbeddingSession | None,
    ) -> None:
        start = perf_counter()
        sha = ingestion.commit_sha
        if (
            ingestion.repository_id != repository_id
            or any(
                (chunk.repository_id, chunk.commit_sha) != (repository_id, sha)
                for chunk in ingestion.chunks
            )
            or len({chunk.chunk_id for chunk in ingestion.chunks}) != len(ingestion.chunks)
        ):
            raise ValueError("Retrieval corpus contains inconsistent or duplicate evidence")
        if (mode == RetrievalMode.LEXICAL) != (session is None):
            raise ValueError("Retrieval mode and embedding session do not agree")
        chunks = ingestion.chunks[: config.max_chunks]
        self.embeddings: list[EmbeddedPart] = []
        self.embedding_model = session.model if session is not None else None
        self.model = self.embedding_model.info if self.embedding_model is not None else None
        if self.embedding_model is not None:
            chunks, self.embeddings = build_semantic_index(chunks, self.embedding_model, config)

        self.chunks = {chunk.chunk_id: chunk for chunk in chunks}
        self.mode = mode
        self.config = config
        self.lexical_index = (
            BM25Index({key: chunk.retrieval_text for key, chunk in self.chunks.items()})
            if mode != RetrievalMode.SEMANTIC
            else None
        )
        identity = [
            "retrieval-corpus-v1",
            repository_id,
            sha,
            config.strategy,
            config.chunking.model_dump(),
            "technical-unicode-v1",
            "recursive-midpoint-v1",
            self.model.model_dump() if self.model is not None else None,
            [
                (key, sha256(chunk.retrieval_text.encode()).hexdigest())
                for key, chunk in self.chunks.items()
            ],
        ]
        self.corpus_id = sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        self.indexing_complete = len(chunks) == len(ingestion.chunks)
        self.ingestion_complete = ingestion.summary.complete
        self.warnings = []
        if not self.ingestion_complete:
            self.warnings.append("Pinned documentation ingestion was incomplete.")
        if not self.indexing_complete:
            self.warnings.append(
                "Retrieval limits excluded whole chunks from the searchable corpus."
            )
        self.indexing_seconds = perf_counter() - start

    def search(self, query: str, top_k: int) -> list[RetrievalHit]:
        config, corpus = self.config, self.chunks
        semantic: dict[str, tuple[float, EmbeddingSpan]] = {}
        if self.embedding_model is not None and self.embeddings:
            semantic = semantic_scores(
                self.embeddings,
                self.embedding_model.encode_query(query),
                self.embedding_model.info.dimensions,
            )
        lexical = (
            self.lexical_index.search(query, k1=config.k1, b=config.b)
            if self.lexical_index is not None
            else {}
        )
        semantic_values = {key: score for key, (score, _) in semantic.items()}
        lex_order = rank_chunks(lexical, corpus, config.lexical_depth)
        sem_order = rank_chunks(semantic_values, corpus, config.semantic_depth)
        lex_ranks = {key: rank for rank, key in enumerate(lex_order, 1)}
        sem_ranks = {key: rank for rank, key in enumerate(sem_order, 1)}
        fused: dict[str, float] = {}
        if self.mode == RetrievalMode.HYBRID:
            fused = reciprocal_rank_fusion((lex_order, sem_order), config.rrf_k)
            order = rank_chunks(fused, corpus, top_k)
        else:
            order = (lex_order if self.mode == RetrievalMode.LEXICAL else sem_order)[:top_k]
        return [
            RetrievalHit.model_validate(
                {
                    **corpus[key].model_dump(),
                    "rank": rank,
                    "lexical_score": lexical[key] if key in lex_ranks else None,
                    "lexical_rank": lex_ranks.get(key),
                    "semantic_score": semantic_values[key] if key in sem_ranks else None,
                    "semantic_rank": sem_ranks.get(key),
                    "best_embedding_span": semantic[key][1] if key in sem_ranks else None,
                    "rrf_score": fused.get(key),
                    "rrf_rank": rank if key in fused else None,
                }
            )
            for rank, key in enumerate(order, 1)
        ]


class RetrievalService:
    def __init__(self, documentation: DocumentationService, provider: EmbeddingProvider) -> None:
        self.documentation = documentation
        self.provider = provider

    @contextmanager
    def session(self, mode: RetrievalMode) -> Iterator[EmbeddingSession | None]:
        if mode == RetrievalMode.LEXICAL:
            yield None
        else:
            with self.provider.session() as session:
                yield session

    def search(self, repository_id: str, request: RetrievalRequest) -> RetrievalResult:
        config = request.configuration
        start = perf_counter()
        ingestion = self.documentation.ingest(
            repository_id, ingestion_request(request.revision, config)
        )
        ingestion_seconds = perf_counter() - start
        search_seconds = 0.0
        with self.session(request.mode) as session:
            if session is not None:
                start = perf_counter()
                token_count = session.model.token_count(request.query)
                limit = session.model.info.max_input_tokens
                if token_count > limit:
                    raise EmbeddingInputError(
                        f"Query contains {token_count} model tokens including special tokens. "
                        f"The local model accepts at most {limit}."
                    )
                search_seconds += perf_counter() - start
            corpus = PreparedCorpus(repository_id, ingestion, request.mode, config, session)
            start = perf_counter()
            hits = corpus.search(request.query, request.top_k)
            search_seconds += perf_counter() - start
        return RetrievalResult(
            repository_id=repository_id,
            commit_sha=ingestion.commit_sha,
            corpus_id=corpus.corpus_id,
            query=request.query,
            mode=request.mode,
            top_k=request.top_k,
            configuration=config,
            model=corpus.model,
            summary=RetrievalSummary(
                ingested_chunks=len(ingestion.chunks),
                corpus_size=len(corpus.chunks),
                embedding_subdivisions=len(corpus.embeddings),
                returned_hits=len(hits),
                indexing_ms=round((ingestion_seconds + corpus.indexing_seconds) * 1000, 3),
                search_ms=round(search_seconds * 1000, 3),
                model_initialization_ms=round(session.initialization_ms, 3) if session else None,
                model_was_loaded=session.was_loaded if session else None,
                ingestion_complete=corpus.ingestion_complete,
                indexing_complete=corpus.indexing_complete,
                complete=corpus.ingestion_complete and corpus.indexing_complete,
            ),
            hits=hits,
            warnings=corpus.warnings,
        )
