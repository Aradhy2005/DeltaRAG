from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from app.schemas.changes import ChangeStatus, CompareRequest, DiffStatus
from app.schemas.repository import MAX_FILE_BYTES, RepositoryId


class SymbolKind(StrEnum):
    MODULE = "MODULE"
    ASSIGNMENT = "ASSIGNMENT"
    FUNCTION = "FUNCTION"
    ASYNC_FUNCTION = "ASYNC_FUNCTION"
    METHOD = "METHOD"
    ASYNC_METHOD = "ASYNC_METHOD"
    CLASS = "CLASS"
    IMPORT = "IMPORT"


class ParameterKind(StrEnum):
    POSITIONAL_ONLY = "POSITIONAL_ONLY"
    POSITIONAL_OR_KEYWORD = "POSITIONAL_OR_KEYWORD"
    VAR_POSITIONAL = "VAR_POSITIONAL"
    KEYWORD_ONLY = "KEYWORD_ONLY"
    VAR_KEYWORD = "VAR_KEYWORD"


class ValueKind(StrEnum):
    ABSENT = "ABSENT"
    LITERAL = "LITERAL"
    EXPRESSION = "EXPRESSION"
    STRUCTURE = "STRUCTURE"


class ChangeCategory(StrEnum):
    CONSTANT_ADDED = "CONSTANT_ADDED"
    CONSTANT_REMOVED = "CONSTANT_REMOVED"
    CONSTANT_VALUE_CHANGED = "CONSTANT_VALUE_CHANGED"
    ASSIGNMENT_ADDED = "ASSIGNMENT_ADDED"
    ASSIGNMENT_REMOVED = "ASSIGNMENT_REMOVED"
    ASSIGNMENT_EXPRESSION_CHANGED = "ASSIGNMENT_EXPRESSION_CHANGED"
    ASSIGNMENT_ANNOTATION_CHANGED = "ASSIGNMENT_ANNOTATION_CHANGED"
    FUNCTION_ADDED = "FUNCTION_ADDED"
    FUNCTION_REMOVED = "FUNCTION_REMOVED"
    FUNCTION_KIND_CHANGED = "FUNCTION_KIND_CHANGED"
    FUNCTION_BODY_CHANGED = "FUNCTION_BODY_CHANGED"
    PARAMETER_ADDED = "PARAMETER_ADDED"
    PARAMETER_REMOVED = "PARAMETER_REMOVED"
    PARAMETER_DEFAULT_CHANGED = "PARAMETER_DEFAULT_CHANGED"
    PARAMETER_ANNOTATION_CHANGED = "PARAMETER_ANNOTATION_CHANGED"
    PARAMETER_ORDER_CHANGED = "PARAMETER_ORDER_CHANGED"
    PARAMETER_KIND_CHANGED = "PARAMETER_KIND_CHANGED"
    RETURN_ANNOTATION_CHANGED = "RETURN_ANNOTATION_CHANGED"
    DECORATOR_CHANGED = "DECORATOR_CHANGED"
    CLASS_ADDED = "CLASS_ADDED"
    CLASS_REMOVED = "CLASS_REMOVED"
    CLASS_BASE_CHANGED = "CLASS_BASE_CHANGED"
    CLASS_BODY_CHANGED = "CLASS_BODY_CHANGED"
    IMPORT_ADDED = "IMPORT_ADDED"
    IMPORT_REMOVED = "IMPORT_REMOVED"
    DOCSTRING_CHANGED = "DOCSTRING_CHANGED"
    UNCLASSIFIED_STRUCTURAL_CHANGE = "UNCLASSIFIED_STRUCTURAL_CHANGE"


class AnalysisIssueCode(StrEnum):
    UNSUPPORTED_LANGUAGE = "UNSUPPORTED_LANGUAGE"
    UNSUPPORTED_OBJECT = "UNSUPPORTED_OBJECT"
    BINARY_SOURCE = "BINARY_SOURCE"
    INVALID_ENCODING = "INVALID_ENCODING"
    INVALID_SYNTAX = "INVALID_SYNTAX"
    UNMAPPED_SOURCE = "UNMAPPED_SOURCE"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    FILE_LIMIT = "FILE_LIMIT"
    FILE_SIZE_LIMIT = "FILE_SIZE_LIMIT"
    SOURCE_BYTES_LIMIT = "SOURCE_BYTES_LIMIT"
    AST_LIMIT = "AST_LIMIT"
    SYMBOL_LIMIT = "SYMBOL_LIMIT"
    CHANGE_LIMIT = "CHANGE_LIMIT"
    AMBIGUOUS_SYMBOLS = "AMBIGUOUS_SYMBOLS"


class FileAnalysisStatus(StrEnum):
    ANALYZED = "ANALYZED"
    NON_STRUCTURAL = "NON_STRUCTURAL"
    PARTIAL = "PARTIAL"
    SKIPPED = "SKIPPED"


class DiffAssociation(StrEnum):
    MATCHED = "MATCHED"
    UNCERTAIN = "UNCERTAIN"
    UNAVAILABLE = "UNAVAILABLE"


class EvidenceAvailability(StrEnum):
    BOTH = "BOTH"
    OLD_ONLY = "OLD_ONLY"
    NEW_ONLY = "NEW_ONLY"
    NONE = "NONE"


class AnalysisOrigin(StrEnum):
    PYTHON_AST = "PYTHON_AST"


class AnalysisLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_files: int = Field(default=60, ge=1, le=200)
    max_file_bytes: int = Field(default=128 * 1024, ge=1, le=MAX_FILE_BYTES)
    max_source_bytes: int = Field(default=512 * 1024, ge=1, le=2 * 1024 * 1024)
    max_ast_nodes: int = Field(default=12_000, ge=1, le=24_000)
    max_symbols: int = Field(default=1_200, ge=1, le=3_000)
    max_changes: int = Field(default=256, ge=1, le=512)
    max_response_bytes: int = Field(default=256 * 1024, ge=4096, le=1024 * 1024)


class SemanticAnalysisRequest(CompareRequest):
    model_config = ConfigDict(extra="forbid")

    limits: AnalysisLimits = Field(default_factory=AnalysisLimits)


class SourceEvidence(BaseModel):
    commit_sha: str
    path: str
    start_line: int
    end_line: int
    start_byte_column: int
    end_byte_column: int
    excerpt: str | None
    content_hash: str


class HunkReference(BaseModel):
    index: int
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    old_changed_line_overlap: bool
    new_changed_line_overlap: bool


class StructuredChange(BaseModel):
    change_id: str
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    language: str = "python"
    analysis_origin: AnalysisOrigin = AnalysisOrigin.PYTHON_AST
    change_type: ChangeCategory
    symbol_type: SymbolKind
    symbol: str
    qualified_name: str
    parent_scope: str | None
    property_name: str
    old_value_kind: ValueKind
    new_value_kind: ValueKind
    old_value: JsonValue
    new_value: JsonValue
    old_fingerprint: str | None
    new_fingerprint: str | None
    old_evidence: SourceEvidence | None
    new_evidence: SourceEvidence | None
    evidence_availability: EvidenceAvailability
    diff_association: DiffAssociation
    hunks: list[HunkReference]
    description: str
    limitations: list[str] = Field(default_factory=list)


class FileAnalysisIssue(BaseModel):
    code: AnalysisIssueCode
    side: str | None = None
    line: int | None = None
    ambiguous_names: list[str] = Field(default_factory=list)


class FileAnalysis(BaseModel):
    old_path: str | None
    new_path: str | None
    git_status: ChangeStatus
    git_diff_status: DiffStatus
    status: FileAnalysisStatus
    records: int
    issues: list[FileAnalysisIssue] = Field(default_factory=list)


class SemanticAnalysisSummary(BaseModel):
    changed_source_files: int
    analyzed_files: int
    non_structural_files: int
    partial_files: int
    skipped_files: int
    unsupported_files: int
    source_bytes_read: int
    extracted_symbols: int
    changes: int
    counts_by_type: dict[ChangeCategory, int]
    complete: bool


class SemanticAnalysisResult(BaseModel):
    repository_id: RepositoryId
    base_sha: str
    head_sha: str
    limits: AnalysisLimits
    summary: SemanticAnalysisSummary
    files: list[FileAnalysis]
    changes: list[StructuredChange]
    warnings: list[str]


class SemanticAnalysisPreview(SemanticAnalysisResult):
    preview_complete: bool
    file_details_complete: bool
