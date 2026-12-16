from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.documentation import (
    ChunkingConfiguration,
    ChunkStrategy,
    DirectoryName,
    DocumentationChunk,
    DocumentationIngestionRequest,
    IngestionLimits,
)
from app.schemas.repository import RepositoryId, Revision


class RetrievalMode(StrEnum):
    LEXICAL = "LEXICAL"
    SEMANTIC = "SEMANTIC"
    HYBRID = "HYBRID"


class RetrievalConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    strategy: ChunkStrategy = ChunkStrategy.SECTION_AWARE
    chunking: ChunkingConfiguration = Field(default_factory=ChunkingConfiguration)
    ingestion: IngestionLimits = Field(default_factory=IngestionLimits)
    excluded_directories: tuple[DirectoryName, ...] = Field(
        default=DocumentationIngestionRequest.model_fields["excluded_directories"].default,
        max_length=16,
    )
    k1: FiniteFloat = Field(default=1.5, gt=0, le=5)
    b: FiniteFloat = Field(default=0.75, ge=0, le=1)
    rrf_k: int = Field(default=60, ge=1, le=1000)
    lexical_depth: int = Field(default=100, ge=1, le=512)
    semantic_depth: int = Field(default=100, ge=1, le=512)
    max_chunks: int = Field(default=256, ge=1, le=512)
    max_embedding_chars: int = Field(default=512_000, ge=1, le=2_000_000)
    max_subdivisions: int = Field(default=1024, ge=1, le=2048)
    batch_size: int = Field(default=16, ge=1, le=32)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class RetrievalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    revision: Revision
    query: str = Field(min_length=1, max_length=4096)
    mode: RetrievalMode = RetrievalMode.LEXICAL
    top_k: int = Field(default=5, ge=1, le=50)
    configuration: RetrievalConfiguration = Field(default_factory=RetrievalConfiguration)


class EmbeddingModelInfo(BaseModel):
    model_id: str
    revision: str
    library_version: str
    transformers_version: str
    torch_version: str
    dimensions: int = Field(ge=1, le=4096)
    max_input_tokens: int = Field(ge=1)
    device: str
    max_concurrent_inferences: int = Field(ge=1)
    max_concurrent_sessions: int = Field(default=1, ge=1)


class EmbeddingSpan(BaseModel):
    # Half-open character offsets into the parent's exact retrieval_text.
    start: int
    end: int
    token_count: int


class RetrievalRanking(BaseModel):
    rank: int
    lexical_score: float | None = None
    lexical_rank: int | None = None
    semantic_score: float | None = None
    semantic_rank: int | None = None
    rrf_score: float | None = None
    rrf_rank: int | None = None
    best_embedding_span: EmbeddingSpan | None = None


class RetrievalHit(RetrievalRanking, DocumentationChunk):
    pass


class RetrievalSummary(BaseModel):
    ingested_chunks: int
    corpus_size: int
    embedding_subdivisions: int
    returned_hits: int
    indexing_ms: float
    search_ms: float
    model_initialization_ms: float | None
    model_was_loaded: bool | None
    ingestion_complete: bool
    indexing_complete: bool
    complete: bool


class RetrievalResult(BaseModel):
    repository_id: RepositoryId
    commit_sha: str
    corpus_id: str
    query: str
    mode: RetrievalMode
    top_k: int
    configuration: RetrievalConfiguration
    lexical_tokenizer: str = "technical-unicode-v1"
    embedding_subdivision: str = "recursive-midpoint-v1"
    model: EmbeddingModelInfo | None
    summary: RetrievalSummary
    hits: list[RetrievalHit]
    warnings: list[str]


class RetrievalPreview(RetrievalResult):
    preview_complete: bool
