from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.deltarag import ChangeCandidate, DeltaRAGAnalysisRequest, DeltaRAGAnalysisSummary
from app.schemas.repository import RepositoryId
from app.schemas.retrieval import EmbeddingModelInfo
from app.schemas.semantic_changes import StructuredChange

type Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class VerificationMode(StrEnum):
    HEAD_ONLY = "HEAD_ONLY"
    TEMPORAL = "TEMPORAL"


class ClaimCategory(StrEnum):
    DECLARATION = "DECLARATION"
    SIGNATURE = "SIGNATURE"
    BEHAVIOR = "BEHAVIOR"
    OTHER = "OTHER"


class ClaimLifecycle(StrEnum):
    UNCHANGED = "UNCHANGED"
    MODIFIED = "MODIFIED"
    ADDED = "ADDED"
    REMOVED = "REMOVED"
    UNALIGNED = "UNALIGNED"
    NOT_EVALUATED = "NOT_EVALUATED"


class VerificationState(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class TemporalState(StrEnum):
    NEWLY_INTRODUCED_DRIFT = "NEWLY_INTRODUCED_DRIFT"
    PRE_EXISTING_DRIFT = "PRE_EXISTING_DRIFT"
    RESOLVED_DRIFT = "RESOLVED_DRIFT"
    NO_DETECTED_DRIFT = "NO_DETECTED_DRIFT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class EvidenceType(StrEnum):
    DOCUMENTATION = "DOCUMENTATION"
    SOURCE = "SOURCE"
    DIFF = "DIFF"
    CONTEXT = "CONTEXT"
    USAGE = "USAGE"


class EvidenceReference(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence_id: Identifier
    repository_id: RepositoryId
    commit_sha: str
    path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    content: str
    evidence_type: EvidenceType


class DocumentationClaim(BaseModel):
    claim_id: Identifier
    chunk_id: Identifier | None
    category: ClaimCategory
    quotation: EvidenceReference


class EvidenceBundle(BaseModel):
    claim_id: Identifier
    commit_sha: str
    source: list[EvidenceReference]
    limitations: list[str]


class ModelClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    quotation: str = Field(min_length=1, max_length=800)
    category: ClaimCategory


class ModelClaims(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    claims: list[ModelClaim] = Field(max_length=16)


class ModelDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    claim_id: Identifier
    verification_state: VerificationState
    supporting_evidence_ids: list[Identifier] = Field(max_length=8)
    contradicting_evidence_ids: list[Identifier] = Field(max_length=8)
    concise_reason: str = Field(min_length=1, max_length=500)
    missing_evidence: list[Annotated[str, StringConstraints(max_length=180)]] = Field(max_length=5)
    limitations: list[Annotated[str, StringConstraints(max_length=180)]] = Field(max_length=5)


class ClaimVerification(ModelDecision):
    commit_sha: str
    assessed_by: Literal["MODEL", "POLICY"]
    citations_validated: bool


class TemporalFinding(BaseModel):
    finding_id: Identifier
    change_id: Identifier
    chunk_id: Identifier
    lifecycle: ClaimLifecycle
    alignment_reason: str
    classification: TemporalState | None
    synchronized_update: bool = False
    claim: DocumentationClaim
    base_claim: DocumentationClaim | None = None
    base_verification: ClaimVerification | None = None
    head_verification: ClaimVerification | None = None
    base_evidence: EvidenceBundle | None = None
    head_evidence: EvidenceBundle | None = None
    candidate: ChangeCandidate | None = None
    change: StructuredChange


class VerificationConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_evidence_bytes: int = Field(default=2600, ge=256, le=10000)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class VerificationRequest(DeltaRAGAnalysisRequest):
    verification_mode: VerificationMode = VerificationMode.TEMPORAL
    verification: VerificationConfiguration = Field(default_factory=VerificationConfiguration)


class OracleSelector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: Identifier
    chunk_id: Identifier


class OracleVerificationRequest(VerificationRequest):
    selections: list[OracleSelector] = Field(min_length=1, max_length=32)


class LLMMetadata(BaseModel):
    provider: str
    model: str
    revision: str | None = None
    temperature: float = 0
    max_input_tokens: int
    max_output_tokens: int
    timeout_seconds: float
    retries: int


class VerificationSummary(BaseModel):
    retrieved_candidates: int
    selected_candidates: int
    extracted_claims: int
    verified_claims: int
    skipped_claims: int
    uncertain_findings: int
    failed_candidates: int
    failed_operations: int
    model_calls: int
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: float
    complete: bool


class DocumentationImpactReport(BaseModel):
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    evaluation: Literal["END_TO_END", "ORACLE_CANDIDATES"]
    verification_mode: VerificationMode
    query_strategy: str | None
    query_builder_version: str | None
    retrieval_mode: str | None
    top_k: int | None
    corpus_id: str | None
    embedding_model: EmbeddingModelInfo | None
    retrieval_summary: DeltaRAGAnalysisSummary | None
    retrieval_configuration: dict[str, object]
    verification: VerificationConfiguration
    runtime_limits: dict[str, int | float]
    model: LLMMetadata
    prompt_hashes: dict[str, str]
    prompt_version: str
    candidates: list[ChangeCandidate]
    findings: list[TemporalFinding]
    summary: VerificationSummary
    warnings: list[str]


class VerificationPreview(DocumentationImpactReport):
    preview_complete: bool
