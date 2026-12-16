from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

RepositoryId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Revision = Annotated[str, StringConstraints(min_length=1, max_length=255)]
MAX_HISTORY = 100
MAX_PAGE_SIZE = 200
MAX_RANGE_LINES = 1000
MAX_FILE_BYTES = 256 * 1024


class FileCategory(StrEnum):
    SOURCE_CODE = "SOURCE_CODE"
    DOCUMENTATION = "DOCUMENTATION"
    CONFIGURATION = "CONFIGURATION"
    TEST = "TEST"
    BINARY = "BINARY"
    OTHER = "OTHER"


class ObjectKind(StrEnum):
    FILE = "file"
    SYMLINK = "symlink"
    SUBMODULE = "submodule"
    UNSUPPORTED = "unsupported"


class ContentStatus(StrEnum):
    TEXT = "text"
    BINARY = "binary"
    TOO_LARGE = "too_large"
    UNSUPPORTED = "unsupported"


class RepositoryReference(BaseModel):
    repository_id: RepositoryId
    name: str


class RepositoryInfo(RepositoryReference):
    head_sha: str | None
    branch: str | None
    detached: bool
    has_history: bool


class CommitInfo(BaseModel):
    sha: str
    short_sha: str
    parents: list[str]
    subject: str
    timestamp: AwareDatetime


class CommitHistory(BaseModel):
    commit_sha: str | None
    commits: list[CommitInfo]


class SnapshotFile(BaseModel):
    path: str
    object_id: str
    mode: str
    kind: ObjectKind
    category: FileCategory
    size_bytes: int | None


class SnapshotPage(BaseModel):
    commit_sha: str
    files: list[SnapshotFile]
    next_offset: int | None


class SnapshotContent(BaseModel):
    commit_sha: str
    file: SnapshotFile
    status: ContentStatus
    content: str | None = None
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    total_lines: int | None = Field(default=None, ge=0)
