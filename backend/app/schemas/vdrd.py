from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.repository import RepositoryId, Revision
from app.schemas.requirements import (
    Category,
    CommitSha,
    DocumentationRequirement,
    ExtractionDiagnostic,
    ExtractionSummary,
    RequirementEvidence,
)


class Evolution(StrEnum):
    ADDED = "ADDED"
    REMOVED = "REMOVED"
    MODIFIED = "MODIFIED"
    UNCHANGED = "UNCHANGED"


class SideState(StrEnum):
    APPLICABLE = "APPLICABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNKNOWN = "UNKNOWN"
    ABSENT = "ABSENT"
    AMBIGUOUS = "AMBIGUOUS"


class Uncertainty(StrEnum):
    DUPLICATE_ID = "DUPLICATE_ID"
    INCOMPATIBLE_IDENTITY = "INCOMPATIBLE_IDENTITY"
    UNKNOWN_APPLICABILITY = "UNKNOWN_APPLICABILITY"
    UNCONFIRMED_ABSENCE = "UNCONFIRMED_ABSENCE"
    FACT_EQUIVALENCE = "FACT_EQUIVALENCE"


class AlignmentMethod(StrEnum):
    EXACT_ID = "EXACT_ID"
    ONE_SIDED_ID = "ONE_SIDED_ID"
    AMBIGUOUS_ID = "AMBIGUOUS_ID"


class RequirementDiffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_revision: Revision
    target_revision: Revision
    policy_version: str | None = Field(default=None, min_length=1, max_length=32)
    max_records: int = Field(default=100, ge=1, le=400, strict=True)


class ComparisonSide(BaseModel):
    state: SideState
    requirements: list[DocumentationRequirement]
    absence_confirmed: bool = False
    absence_evidence: list[RequirementEvidence] = Field(default_factory=list)


class FactChange(BaseModel):
    scope: str | None
    name: str
    components: list[str]


class RequirementComparison(BaseModel):
    requirement_id: str
    category: Category | None
    policy_version: str
    alignment: AlignmentMethod
    status: Literal["RESOLVED", "UNRESOLVED"] = "RESOLVED"
    evolution: Evolution | None = None
    uncertainty: Uncertainty | None = None
    explanation: str
    base: ComparisonSide
    target: ComparisonSide
    changed_fact_components: list[FactChange] = Field(default_factory=list)

    @model_validator(mode="after")
    def exclusive_outcome(self) -> Self:
        if (self.evolution is None) == (self.uncertainty is None):
            raise ValueError("A comparison must have one evolution or uncertainty outcome")
        if (self.status == "UNRESOLVED") != (self.uncertainty is not None):
            raise ValueError("Comparison status must agree with its outcome")
        return self


class ExtractionStatus(BaseModel):
    commit_sha: CommitSha
    summary: ExtractionSummary
    diagnostics: list[ExtractionDiagnostic]


class DiffCounts(BaseModel):
    added: int = 0
    removed: int = 0
    modified: int = 0
    unchanged: int = 0
    unresolved: int = 0
    excluded_non_applicable: int = 0


class RequirementDiffResult(BaseModel):
    repository_id: RepositoryId
    policy_version: str
    policy_fingerprint: str
    base: ExtractionStatus
    target: ExtractionStatus
    counts: DiffCounts
    records: list[RequirementComparison]
    omitted_records: int = 0
    rename_alignment: bool = False
