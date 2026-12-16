from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.changes import CompareRequest
from app.schemas.documentation import DocumentationChunk
from app.schemas.repository import RepositoryId
from app.schemas.retrieval import (
    EmbeddingModelInfo,
    RetrievalConfiguration,
    RetrievalMode,
    RetrievalRanking,
)
from app.schemas.semantic_changes import (
    AnalysisLimits,
    ChangeCategory,
    FileAnalysis,
    StructuredChange,
)


class ChangeQueryStrategy(StrEnum):
    UNSTRUCTURED_DELTA = "UNSTRUCTURED_DELTA"
    STRUCTURED_DELTA = "STRUCTURED_DELTA"


class ChangeQueryConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_chars: int = Field(default=768, ge=128, le=4096)
    max_model_tokens: int = Field(default=256, ge=16, le=256)
    max_raw_fields: int = Field(default=64, ge=2, le=128)


class DeltaRAGConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis: AnalysisLimits = Field(default_factory=AnalysisLimits)
    query: ChangeQueryConfiguration = Field(default_factory=ChangeQueryConfiguration)
    retrieval: RetrievalConfiguration = Field(default_factory=RetrievalConfiguration)
    max_queries: int = Field(default=32, ge=1, le=128)
    max_associations: int = Field(default=256, ge=1, le=1024)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class DeltaRAGAnalysisRequest(CompareRequest):
    model_config = ConfigDict(extra="forbid")

    query_strategy: ChangeQueryStrategy = ChangeQueryStrategy.STRUCTURED_DELTA
    retrieval_mode: RetrievalMode = RetrievalMode.HYBRID
    top_k: int = Field(default=5, ge=1, le=50)
    configuration: DeltaRAGConfiguration = Field(default_factory=DeltaRAGConfiguration)


class GeneratedChangeQuery(BaseModel):
    query_id: str
    strategy: ChangeQueryStrategy
    builder_version: Literal["1.0.0"] = "1.0.0"
    change_id: str
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    text: str
    used_fields: list[str]
    omitted_fields: list[str]
    configuration: ChangeQueryConfiguration
    model_token_limit: int | None
    model_tokens: int | None


class ChangeCandidate(RetrievalRanking):
    change_id: str
    query_ids: list[str]
    change_type: ChangeCategory
    qualified_symbol: str
    chunk_id: str


class ChangeOutcome(StrEnum):
    NO_CANDIDATES = "NO_CANDIDATES"
    INCOMPLETE_SEARCH = "INCOMPLETE_SEARCH"
    QUERY_UNAVAILABLE = "QUERY_UNAVAILABLE"
    QUERY_LIMIT = "QUERY_LIMIT"
    CANDIDATE_LIMIT = "CANDIDATE_LIMIT"


class UnmatchedChange(BaseModel):
    change_id: str
    status: ChangeOutcome
    reason: str


class DeltaRAGAnalysisSummary(BaseModel):
    structured_changes: int
    queried_changes: int
    matched_changes: int
    unmatched_or_limited_changes: int
    candidate_associations: int
    distinct_chunks: int
    ingested_chunks: int
    indexed_chunks: int
    embedded_subdivisions: int
    source_complete: bool
    ingestion_complete: bool
    indexing_complete: bool
    queries_complete: bool
    candidates_complete: bool
    complete: bool
    source_ms: float
    ingestion_ms: float
    indexing_ms: float
    query_generation_ms: float
    retrieval_ms: float
    model_initialization_ms: float | None
    model_was_loaded: bool | None
    total_ms: float


class DeltaRAGAnalysisResult(BaseModel):
    method_version: Literal["1.0.0"] = "1.0.0"
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    corpus_id: str
    query_strategy: ChangeQueryStrategy
    retrieval_mode: RetrievalMode
    top_k: int
    configuration: DeltaRAGConfiguration
    model: EmbeddingModelInfo | None
    summary: DeltaRAGAnalysisSummary
    changes: list[StructuredChange]
    file_analysis: list[FileAnalysis]
    queries: list[GeneratedChangeQuery]
    candidates: list[ChangeCandidate]
    documents: list[DocumentationChunk]
    unmatched: list[UnmatchedChange]
    warnings: list[str]


class DeltaRAGAnalysisPreview(DeltaRAGAnalysisResult):
    preview_complete: bool
    file_analysis_preview_complete: bool
