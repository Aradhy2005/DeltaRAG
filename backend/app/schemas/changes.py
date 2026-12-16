from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.repository import FileCategory, Revision


class ChangeStatus(StrEnum):
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"
    TYPE_CHANGED = "type_changed"


class DiffStatus(StrEnum):
    AVAILABLE = "available"
    NO_TEXT_CHANGE = "no_text_change"
    BINARY = "binary"
    UNSUPPORTED = "unsupported"
    TOO_LARGE = "too_large"
    BUDGET_EXCEEDED = "budget_exceeded"


class LineKind(StrEnum):
    CONTEXT = "context"
    ADDED = "added"
    REMOVED = "removed"


class DiffLine(BaseModel):
    kind: LineKind
    text: str
    old_line: int | None
    new_line: int | None
    has_newline: bool = True


class DiffHunk(BaseModel):
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLine]


class FileChange(BaseModel):
    status: ChangeStatus
    old_path: str | None
    new_path: str | None
    old_mode: str | None
    new_mode: str | None
    old_object_id: str | None
    new_object_id: str | None
    category: FileCategory
    similarity: int | None = None
    diff_status: DiffStatus
    added_lines: int | None = None
    removed_lines: int | None = None
    hunks: list[DiffHunk] = Field(default_factory=list)


class ChangeSummary(BaseModel):
    files_changed: int
    files_with_line_counts: int
    added_lines: int
    removed_lines: int
    by_status: dict[ChangeStatus, int]


class RevisionComparison(BaseModel):
    base_sha: str
    head_sha: str
    rename_threshold: int
    files: list[FileChange]
    summary: ChangeSummary


class CompareRequest(BaseModel):
    base_revision: Revision
    head_revision: Revision
