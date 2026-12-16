from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.repository import MAX_FILE_BYTES, RepositoryId, Revision


class ChunkStrategy(StrEnum):
    SECTION_AWARE = "SECTION_AWARE"
    FIXED_SIZE = "FIXED_SIZE"


class ChunkingConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    target_chars: int = Field(default=1200, ge=128, le=8000)
    max_chars: int = Field(default=2000, ge=128, le=8000)
    overlap_chars: int = Field(default=150, ge=0, le=500)

    @model_validator(mode="after")
    def validate_sizes(self) -> Self:
        if self.target_chars > self.max_chars:
            raise ValueError("target_chars must not exceed max_chars")
        if self.overlap_chars > self.target_chars // 2:
            raise ValueError("overlap_chars must not exceed half of target_chars")
        return self


DirectoryName = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")]


class IngestionLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_documents: int = Field(default=100, ge=1, le=200)
    max_file_bytes: int = Field(default=128 * 1024, ge=1, le=MAX_FILE_BYTES)
    max_source_bytes: int = Field(default=512 * 1024, ge=1, le=2 * 1024 * 1024)
    max_chunks: int = Field(default=256, ge=1, le=512)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class DocumentationIngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: Revision
    strategy: ChunkStrategy = ChunkStrategy.SECTION_AWARE
    chunking: ChunkingConfiguration = Field(default_factory=ChunkingConfiguration)
    limits: IngestionLimits = Field(default_factory=IngestionLimits)
    excluded_directories: tuple[DirectoryName, ...] = Field(
        default=("node_modules", "vendor", "build", "dist", "_build", "generated", ".venv"),
        max_length=16,
    )


class SourceEvidence(BaseModel):
    repository_id: RepositoryId
    commit_sha: str
    path: str
    heading: str | None
    heading_path: tuple[str, ...]
    start_line: int
    end_line: int
    start_offset: int
    end_offset: int
    source_content: str
    content_hash: str
    ordinal: int


class DocumentationSection(SourceEvidence):
    section_id: str


class DocumentationChunk(SourceEvidence):
    chunk_id: str
    location_id: str
    retrieval_text: str
    continuation: bool


class SkipReason(StrEnum):
    EXCLUDED_DIRECTORY = "excluded_directory"
    UNSUPPORTED_FORMAT = "unsupported_format"
    UNSUPPORTED_OBJECT = "unsupported_object"
    BINARY_CONTENT = "binary_content"
    EMPTY_DOCUMENT = "empty_document"
    FILE_SIZE_LIMIT = "file_size_limit"
    DOCUMENT_LIMIT = "document_limit"
    SOURCE_BYTES_LIMIT = "source_bytes_limit"
    CHUNK_LIMIT = "chunk_limit"
    PROVENANCE_UNAVAILABLE = "provenance_unavailable"
    STRUCTURE_LIMIT = "structure_limit"


class SkippedDocument(BaseModel):
    path: str
    reason: SkipReason


class IngestionSummary(BaseModel):
    discovered_documents: int
    processed_documents: int
    skipped_documents: int
    sections: int
    chunks: int
    source_bytes_read: int
    skip_counts: dict[SkipReason, int]
    complete: bool


class IngestionMetadata(BaseModel):
    repository_id: RepositoryId
    commit_sha: str
    configuration: DocumentationIngestionRequest
    summary: IngestionSummary


class DocumentationIngestionResult(IngestionMetadata):
    sections: list[DocumentationSection]
    chunks: list[DocumentationChunk]
    skipped: list[SkippedDocument]


class DocumentationIngestionPreview(IngestionMetadata):
    chunks: list[DocumentationChunk]
    skipped: list[SkippedDocument]
    preview_complete: bool
    skip_details_complete: bool
