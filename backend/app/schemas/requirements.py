from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.repository import RepositoryId, Revision

CommitSha = Annotated[str, StringConstraints(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]


class Category(StrEnum):
    PROJECT = "PROJECT_IDENTITY"
    RUNTIME = "RUNTIME_COMPATIBILITY"
    INSTALLATION = "INSTALLATION_PREREQUISITES"
    DEPENDENCY = "DEPENDENCIES"
    CLI = "CLI_USAGE"
    CONFIGURATION = "USER_CONFIGURATION"


class Applicability(StrEnum):
    APPLICABLE = "APPLICABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNKNOWN = "UNKNOWN"


class FactState(StrEnum):
    DECLARED = "DECLARED"
    DERIVED = "DERIVED"
    CONFLICTING = "CONFLICTING"
    UNRESOLVED = "UNRESOLVED"


class Method(StrEnum):
    TOML = "TOML_DECLARATION"
    INI = "INI_DECLARATION"
    REQUIREMENTS = "REQUIREMENTS_DECLARATION"
    ENV_EXAMPLE = "ENV_EXAMPLE_DECLARATION"
    PYTHON_AST = "PYTHON_AST"


class Issue(StrEnum):
    DISCOVERY_LIMIT = "DISCOVERY_LIMIT"
    FILE_LIMIT = "FILE_LIMIT"
    FACT_LIMIT = "FACT_LIMIT"
    UNSAFE_SOURCE = "UNSAFE_SOURCE"
    UNREADABLE_SOURCE = "UNREADABLE_SOURCE"
    MALFORMED_SOURCE = "MALFORMED_SOURCE"
    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
    UNSUPPORTED_DECLARATION = "UNSUPPORTED_DECLARATION"
    DYNAMIC_DECLARATION = "DYNAMIC_DECLARATION"
    IDENTITY_COLLISION = "IDENTITY_COLLISION"
    CONFLICTING_DECLARATION = "CONFLICTING_DECLARATION"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"
    UNRESOLVED_TARGET = "UNRESOLVED_TARGET"


class ExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: Revision


class RequirementEvidence(BaseModel):
    repository_id: RepositoryId
    commit_sha: CommitSha
    path: str
    location: list[str] = Field(min_length=1)
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    method: Method
    support: str

    @model_validator(mode="after")
    def validate_range(self) -> "RequirementEvidence":
        if (self.start_line is None) != (self.end_line is None):
            raise ValueError("Both line endpoints are required for a line range")
        if (
            self.start_line is not None
            and self.end_line is not None
            and self.end_line < self.start_line
        ):
            raise ValueError("Line range is reversed")
        return self


class FactValue(BaseModel):
    name: str
    scope: str | None = None
    constraint: str | None = None
    target: str | None = None
    extras: list[str] = Field(default_factory=list)


class RepositoryFact(BaseModel):
    fact_id: str
    category: Category
    state: FactState
    alternatives: list[FactValue]
    evidence: list[RequirementEvidence]


class DocumentationRequirement(BaseModel):
    requirement_id: str
    category: Category
    required_information: str
    applicability: Applicability
    policy_rule_id: str
    policy_version: str
    expected_facts: list[FactValue]
    fact_ids: list[str]
    evidence: list[RequirementEvidence]
    methods: list[Method]
    limitations: list[Issue]


class ExtractionDiagnostic(BaseModel):
    code: Issue
    categories: list[Category]
    path: str | None = None


class ExtractionSummary(BaseModel):
    complete: bool
    files_read: int = Field(ge=0)
    fact_count: int = Field(ge=0)
    applicable: int = Field(ge=0)
    not_applicable: int = Field(ge=0)
    unknown: int = Field(ge=0)


class ExtractionResult(BaseModel):
    repository_id: RepositoryId
    commit_sha: CommitSha
    policy_version: str
    facts: list[RepositoryFact]
    requirements: list[DocumentationRequirement]
    diagnostics: list[ExtractionDiagnostic]
    summary: ExtractionSummary
