from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.changes import CompareRequest
from app.schemas.documentation import ChunkingConfiguration, IngestionLimits
from app.schemas.documentation import SourceEvidence as DocumentationEvidence
from app.schemas.repository import RepositoryId
from app.schemas.semantic_changes import AnalysisLimits, ChangeCategory, SourceEvidence


class ReferenceKind(StrEnum):
    QUALIFIED_SYMBOL = "QUALIFIED_SYMBOL"
    SYMBOL = "SYMBOL"
    RELATIVE_PATH = "RELATIVE_PATH"
    NORMALIZED_IDENTIFIER = "NORMALIZED_IDENTIFIER"
    PARAMETER = "PARAMETER"


class MatchStrategy(StrEnum):
    QUALIFIED_EXACT = "QUALIFIED_EXACT"
    PATH_EXACT = "PATH_EXACT"
    IDENTIFIER_EXACT = "IDENTIFIER_EXACT"
    QUALIFIED_CASEFOLD = "QUALIFIED_CASEFOLD"
    IDENTIFIER_CASEFOLD = "IDENTIFIER_CASEFOLD"
    NORMALIZED_SEQUENCE = "NORMALIZED_SEQUENCE"
    CONTEXTUAL_PARAMETER = "CONTEXTUAL_PARAMETER"


class MatchContext(StrEnum):
    PROSE = "PROSE"
    INLINE_CODE = "INLINE_CODE"
    FENCED_CODE = "FENCED_CODE"


class ImpactClassification(StrEnum):
    REFERENCE_MATCH = "REFERENCE_MATCH"
    POTENTIAL_OUTDATED_LITERAL = "POTENTIAL_OUTDATED_LITERAL"
    POTENTIAL_OUTDATED_REFERENCE = "POTENTIAL_OUTDATED_REFERENCE"
    NO_MATCH = "NO_MATCH"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


type FindingClassification = Literal[
    ImpactClassification.POTENTIAL_OUTDATED_LITERAL,
    ImpactClassification.POTENTIAL_OUTDATED_REFERENCE,
]
type UnmatchedClassification = Literal[
    ImpactClassification.NO_MATCH, ImpactClassification.INSUFFICIENT_EVIDENCE
]


class BaselineLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_references: int = Field(default=1200, ge=1, le=4096)
    max_comparisons: int = Field(default=20_000, ge=1, le=100_000)
    max_candidates_per_change: int = Field(default=12, ge=1, le=32)
    max_candidates: int = Field(default=256, ge=1, le=512)
    max_findings: int = Field(default=128, ge=1, le=256)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class BaselineConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluate_rules: bool = True
    analysis: AnalysisLimits = Field(default_factory=AnalysisLimits)
    ingestion: IngestionLimits = Field(default_factory=IngestionLimits)
    chunking: ChunkingConfiguration = Field(default_factory=ChunkingConfiguration)
    limits: BaselineLimits = Field(default_factory=BaselineLimits)


class BaselineRequest(CompareRequest):
    model_config = ConfigDict(extra="forbid")

    configuration: BaselineConfiguration = Field(default_factory=BaselineConfiguration)


class CodeReference(BaseModel):
    kind: ReferenceKind
    text: str
    origin: str
    requires_path_context: bool = False


class DocumentationExcerpt(BaseModel):
    commit_sha: str
    path: str
    start_line: int
    end_line: int
    start_offset: int
    end_offset: int
    text: str


class ReferenceMatch(BaseModel):
    reference: CodeReference
    strategy: MatchStrategy
    context: MatchContext
    evidence: DocumentationExcerpt
    supporting_evidence: DocumentationExcerpt | None = None


class ImpactCandidate(BaseModel):
    candidate_id: str
    classification: Literal[ImpactClassification.REFERENCE_MATCH] = (
        ImpactClassification.REFERENCE_MATCH
    )
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    change_id: str
    change_category: ChangeCategory
    qualified_symbol: str
    chunk_id: str
    overlapping_chunk_ids: list[str]
    documentation: DocumentationEvidence
    old_source: SourceEvidence | None
    new_source: SourceEvidence | None
    source_limitations: list[str]
    matched_references: list[ReferenceMatch]
    rank: int
    explanation: str


class DeterministicFinding(BaseModel):
    finding_id: str
    classification: FindingClassification
    rule: str
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    change_id: str
    qualified_symbol: str
    candidate_id: str
    chunk_id: str
    documentation: DocumentationExcerpt
    matched_reference: ReferenceMatch
    old_source: SourceEvidence | None
    new_source: SourceEvidence | None
    explanation: str


class UnmatchedChange(BaseModel):
    change_id: str
    change_category: ChangeCategory
    qualified_symbol: str
    classification: UnmatchedClassification
    reason: str


class BaselineSummary(BaseModel):
    structured_changes: int
    ingested_documents: int
    ingested_chunks: int
    matched_changes: int
    unmatched_changes: int
    unique_affected_documents: int
    candidates: int
    findings: int
    references: int
    comparisons: int
    duration_ms: float
    source_complete: bool
    documentation_complete: bool
    matching_complete: bool
    rules_complete: bool
    complete: bool


class BaselineResult(BaseModel):
    method_id: Literal["B0"] = "B0"
    method_version: Literal["1.0.0"] = "1.0.0"
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    configuration: BaselineConfiguration
    summary: BaselineSummary
    candidates: list[ImpactCandidate]
    findings: list[DeterministicFinding]
    unmatched: list[UnmatchedChange]
    warnings: list[str]


class BaselinePreview(BaselineResult):
    preview_complete: bool
