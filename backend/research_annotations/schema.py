import re
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.ingestion.exceptions import InvalidSnapshotPath
from app.ingestion.repository_service import validate_snapshot_path
from app.schemas.requirements import Applicability, Category, CommitSha

RepositoryAlias = Annotated[str, StringConstraints(pattern=r"^repo-[0-9]{3,8}$")]
ReviewerAlias = Annotated[str, StringConstraints(pattern=r"^reviewer-[0-9]{3,8}$")]
SemanticKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9._-]{0,95}$")]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
FactText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Origin(StrEnum):
    SYNTHETIC = "SYNTHETIC"
    INDEPENDENT_HUMAN = "INDEPENDENT_HUMAN"


class Priority(StrEnum):
    MANDATORY = "MANDATORY"
    CONDITIONAL = "CONDITIONAL"
    OPTIONAL = "OPTIONAL"


class Confidence(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Unit(Record):
    protocol_version: Literal["1.0.0"] = "1.0.0"
    policy_version: Literal["0.1.0"] = "0.1.0"
    repository_id: RepositoryAlias
    commit_sha: CommitSha
    origin: Origin


class Evidence(Record):
    path: str = Field(max_length=300)
    start_line: int = Field(ge=1, le=65_536, strict=True)
    end_line: int = Field(ge=1, le=65_536, strict=True)

    @model_validator(mode="after")
    def validate_location(self) -> Self:
        try:
            validate_snapshot_path(self.path)
        except InvalidSnapshotPath as exc:
            raise ValueError("Evidence must use a safe repository-relative path") from exc
        if any(
            not re.fullmatch(r"[A-Za-z0-9._ -]+", part)
            or part != part.strip(" ")
            or part.endswith(".")
            or part.lower().startswith(".env")
            and part != ".env.example"
            for part in self.path.split("/")
        ):
            raise ValueError("Evidence path is outside the supported portable source scope")
        if self.end_line < self.start_line or self.end_line - self.start_line >= 100:
            raise ValueError("Evidence must use an ordered line range of at most 100 lines")
        return self


class Reference(Record):
    semantic_key: SemanticKey
    category: Category
    required_information: Description
    expected_facts: tuple[FactText, ...] = Field(max_length=24)
    applicability: Applicability
    priority: Priority
    evidence: tuple[Evidence, ...] = Field(max_length=8)
    confidence: Confidence
    reason: Description

    @model_validator(mode="after")
    def validate_support(self) -> Self:
        if self.applicability == Applicability.APPLICABLE:
            if not self.expected_facts or not self.evidence:
                raise ValueError("Applicable references require expected facts and pinned evidence")
        elif self.expected_facts:
            raise ValueError("Only applicable references carry settled expected facts")
        if self.applicability == Applicability.NOT_APPLICABLE and not self.evidence:
            raise ValueError("Confirmed absence requires positive evidence of a complete scope")
        if len(set(self.expected_facts)) != len(self.expected_facts):
            raise ValueError("Duplicate expected facts")
        cites = {(cite.path, cite.start_line, cite.end_line) for cite in self.evidence}
        if len(cites) != len(self.evidence):
            raise ValueError("Duplicate evidence range")
        return self


class Packet(Record):
    unit: Unit
    reviewer_id: ReviewerAlias
    complete: bool = Field(strict=True)
    references: tuple[Reference, ...] = Field(max_length=192)

    @model_validator(mode="after")
    def unique_keys(self) -> Self:
        if len({ref.semantic_key for ref in self.references}) != len(self.references):
            raise ValueError("Duplicate semantic key in a reviewer packet")
        return self


class Match(Record):
    left_key: SemanticKey
    right_key: SemanticKey


class Alignment(Record):
    unit: Unit
    left_reviewer: ReviewerAlias
    right_reviewer: ReviewerAlias
    decision: Literal["HUMAN_REVIEWED", "SCRIPTED_FIXTURE"]
    matches: tuple[Match, ...] = Field(max_length=192)

    @model_validator(mode="after")
    def validate_pairs(self) -> Self:
        if self.left_reviewer == self.right_reviewer:
            raise ValueError("Alignment requires two distinct reviewers")
        if (self.unit.origin == Origin.SYNTHETIC) != (self.decision == "SCRIPTED_FIXTURE"):
            raise ValueError("The alignment decision must match the annotation origin")
        for keys in ([m.left_key for m in self.matches], [m.right_key for m in self.matches]):
            if len(set(keys)) != len(keys):
                raise ValueError("Alignment must be one-to-one")
        return self
