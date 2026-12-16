from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path, PurePosixPath

from app.changes.change_service import ChangeService
from app.changes.python_parser import PythonAnalysisError, PythonSource, fingerprint, parse_python
from app.changes.structural_comparator import SymbolChange, compare_symbols
from app.changes.symbol_extractor import ExtractedPython, extract_symbols
from app.ingestion.exceptions import InvalidSnapshotPath, RepositoryError
from app.ingestion.file_classifier import SOURCE_EXTENSIONS
from app.ingestion.repository_service import MODES, RepositoryService, validate_snapshot_path
from app.schemas.changes import DiffStatus, FileChange, LineKind, RevisionComparison
from app.schemas.repository import ContentStatus, ObjectKind
from app.schemas.semantic_changes import (
    AnalysisIssueCode,
    AnalysisLimits,
    ChangeCategory,
    DiffAssociation,
    EvidenceAvailability,
    FileAnalysis,
    FileAnalysisIssue,
    FileAnalysisStatus,
    HunkReference,
    SemanticAnalysisRequest,
    SemanticAnalysisResult,
    SemanticAnalysisSummary,
    SourceEvidence,
    StructuredChange,
    ValueKind,
)

MAX_HUNK_REFERENCES = 24


@dataclass
class AnalysisBudget:
    source_bytes: int = 0
    symbols: int = 0


@dataclass(frozen=True)
class ParsedSide:
    source: PythonSource
    extracted: ExtractedPython


@dataclass(frozen=True)
class ComparisonScope:
    repository_id: str
    base_sha: str
    head_sha: str


def _hunks(
    change: FileChange,
    before: SourceEvidence | None,
    after: SourceEvidence | None,
) -> tuple[DiffAssociation, list[HunkReference], bool]:
    if change.diff_status != DiffStatus.AVAILABLE:
        return DiffAssociation.UNAVAILABLE, [], False
    matches: list[HunkReference] = []
    for index, hunk in enumerate(change.hunks, start=1):
        old_overlap = before is not None and any(
            line.kind == LineKind.REMOVED
            and line.old_line is not None
            and before.start_line <= line.old_line <= before.end_line
            for line in hunk.lines
        )
        new_overlap = after is not None and any(
            line.kind == LineKind.ADDED
            and line.new_line is not None
            and after.start_line <= line.new_line <= after.end_line
            for line in hunk.lines
        )
        if old_overlap or new_overlap:
            if len(matches) == MAX_HUNK_REFERENCES:
                return DiffAssociation.MATCHED, matches, True
            matches.append(
                HunkReference(
                    index=index,
                    old_start=hunk.old_start,
                    old_count=hunk.old_count,
                    new_start=hunk.new_start,
                    new_count=hunk.new_count,
                    old_changed_line_overlap=old_overlap,
                    new_changed_line_overlap=new_overlap,
                )
            )
    return (DiffAssociation.MATCHED if matches else DiffAssociation.UNCERTAIN), matches, False


def _description(delta: SymbolChange) -> str:
    name = delta.symbol.qualified_name
    if (
        delta.category == ChangeCategory.CONSTANT_VALUE_CHANGED
        and delta.old is not None
        and delta.new is not None
    ):
        old, new = repr(delta.old.value), repr(delta.new.value)
        if len(old) <= 100 and len(new) <= 100:
            return f"The literal assigned to {name} changed from {old} to {new}."
        return f"The literal assigned to {name} changed."
    label = delta.category.value.lower().replace("_", " ").capitalize()
    return f"{label} for {name} ({delta.property_name})."


def _record(
    scope: ComparisonScope,
    file: FileChange,
    delta: SymbolChange,
    old: ParsedSide | None,
    new: ParsedSide | None,
) -> StructuredChange:
    before = (
        old.source.evidence(scope.base_sha, file.old_path, delta.old_span)
        if old is not None and file.old_path is not None
        else None
    )
    after = (
        new.source.evidence(scope.head_sha, file.new_path, delta.new_span)
        if new is not None and file.new_path is not None
        else None
    )
    association, references, dropped_hunks = _hunks(file, before, after)
    availability = {
        (True, True): EvidenceAvailability.BOTH,
        (True, False): EvidenceAvailability.OLD_ONLY,
        (False, True): EvidenceAvailability.NEW_ONLY,
        (False, False): EvidenceAvailability.NONE,
    }[
        (
            before is not None and before.excerpt is not None,
            after is not None and after.excerpt is not None,
        )
    ]
    limitations = []
    if any(evidence is not None and evidence.excerpt is None for evidence in (before, after)):
        limitations.append(
            "An excerpt exceeds the evidence byte limit. Its coordinates and hash remain available."
        )
    if any(value is not None and value.omitted for value in (delta.old, delta.new)):
        limitations.append(
            "A property exceeds the display byte limit. Its fingerprint remains available."
        )
    if association == DiffAssociation.UNCERTAIN:
        limitations.append(
            "The evidence spans do not overlap changed lines in the available Git hunks."
        )
    if dropped_hunks:
        limitations.append(
            "Additional overlapping Git hunks exceed the per-record reference limit."
        )

    old_fingerprint = delta.old.fingerprint if delta.old is not None else None
    new_fingerprint = delta.new.fingerprint if delta.new is not None else None
    return StructuredChange(
        change_id=fingerprint(
            "python-ast-change-v1",
            scope.repository_id,
            scope.base_sha,
            scope.head_sha,
            file.old_path,
            file.new_path,
            delta.symbol.path,
            delta.symbol.import_key,
            delta.category,
            delta.property_name,
            old_fingerprint,
            new_fingerprint,
        ),
        repository_id=scope.repository_id,
        base_sha=scope.base_sha,
        head_sha=scope.head_sha,
        change_type=delta.category,
        symbol_type=delta.symbol.kind,
        symbol=delta.symbol.name,
        qualified_name=delta.symbol.qualified_name,
        parent_scope=".".join(delta.symbol.scope) or None,
        property_name=delta.property_name,
        old_value=delta.old.value if delta.old is not None else None,
        new_value=delta.new.value if delta.new is not None else None,
        old_value_kind=delta.old.kind if delta.old is not None else ValueKind.ABSENT,
        new_value_kind=delta.new.kind if delta.new is not None else ValueKind.ABSENT,
        old_fingerprint=old_fingerprint,
        new_fingerprint=new_fingerprint,
        old_evidence=before,
        new_evidence=after,
        evidence_availability=availability,
        diff_association=association,
        hunks=references,
        description=_description(delta),
        limitations=limitations,
    )


def _file_result(
    change: FileChange,
    status: FileAnalysisStatus,
    records: int = 0,
    issues: list[FileAnalysisIssue] | None = None,
) -> FileAnalysis:
    return FileAnalysis(
        old_path=change.old_path,
        new_path=change.new_path,
        git_status=change.status,
        git_diff_status=change.diff_status,
        status=status,
        records=records,
        issues=issues or [],
    )


class SemanticChangeService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories
        self.git_changes = ChangeService(repositories)

    def _read_side(
        self,
        root: Path,
        oid: str,
        mode: str,
        limits: AnalysisLimits,
        budget: AnalysisBudget,
    ) -> ParsedSide:
        if MODES.get(mode) != ObjectKind.FILE:
            raise PythonAnalysisError(AnalysisIssueCode.UNSUPPORTED_OBJECT)
        try:
            size = self.repositories.blob_size(root, oid)
            if size > limits.max_file_bytes:
                raise PythonAnalysisError(AnalysisIssueCode.FILE_SIZE_LIMIT)
            if size > limits.max_source_bytes - budget.source_bytes:
                raise PythonAnalysisError(AnalysisIssueCode.SOURCE_BYTES_LIMIT)
            status, raw = self.repositories.blob_bytes(root, oid, mode, size)
        except RepositoryError as exc:
            raise PythonAnalysisError(AnalysisIssueCode.SOURCE_UNAVAILABLE) from exc
        if status != ContentStatus.TEXT or raw is None:
            raise PythonAnalysisError(AnalysisIssueCode.SOURCE_UNAVAILABLE)
        budget.source_bytes += len(raw)
        parsed = parse_python(raw, limits.max_ast_nodes)
        extracted = extract_symbols(parsed, limits.max_symbols - budget.symbols)
        budget.symbols += len(extracted.symbols)
        return ParsedSide(parsed, extracted)

    def _analyze_file(
        self,
        root: Path,
        scope: ComparisonScope,
        file: FileChange,
        limits: AnalysisLimits,
        budget: AnalysisBudget,
        remaining_changes: int,
    ) -> tuple[FileAnalysis, list[StructuredChange]]:
        sides: list[ParsedSide | None] = []
        issues: list[FileAnalysisIssue] = []
        for side, path, oid, mode in (
            ("base", file.old_path, file.old_object_id, file.old_mode),
            ("head", file.new_path, file.new_object_id, file.new_mode),
        ):
            if path is None or oid is None or mode is None:
                sides.append(None)
                continue
            try:
                validate_snapshot_path(path)
                sides.append(self._read_side(root, oid, mode, limits, budget))
            except InvalidSnapshotPath:
                issues.append(FileAnalysisIssue(code=AnalysisIssueCode.UNMAPPED_SOURCE, side=side))
            except PythonAnalysisError as exc:
                issues.append(FileAnalysisIssue(code=exc.code, side=side, line=exc.line))

        if issues:
            return _file_result(file, FileAnalysisStatus.SKIPPED, issues=issues), []

        old, new = sides
        changes, ambiguous = compare_symbols(
            old.extracted if old is not None else None,
            new.extracted if new is not None else None,
        )
        if ambiguous:
            issues.append(
                FileAnalysisIssue(
                    code=AnalysisIssueCode.AMBIGUOUS_SYMBOLS,
                    ambiguous_names=list(ambiguous[:10]),
                )
            )
        selected = list(islice(changes, remaining_changes + 1))
        if len(selected) > remaining_changes:
            issues.append(FileAnalysisIssue(code=AnalysisIssueCode.CHANGE_LIMIT))
            return _file_result(file, FileAnalysisStatus.SKIPPED, issues=issues), []

        try:
            records = [_record(scope, file, delta, old, new) for delta in selected]
        except (PythonAnalysisError, UnicodeDecodeError):
            issues.append(FileAnalysisIssue(code=AnalysisIssueCode.UNMAPPED_SOURCE))
            return _file_result(file, FileAnalysisStatus.SKIPPED, issues=issues), []
        if issues:
            status = FileAnalysisStatus.PARTIAL
        else:
            status = FileAnalysisStatus.ANALYZED if records else FileAnalysisStatus.NON_STRUCTURAL
        return _file_result(file, status, len(records), issues), records

    def analyze(
        self, repository_id: str, request: SemanticAnalysisRequest
    ) -> SemanticAnalysisResult:
        root = self.repositories.open(repository_id)
        base = self.repositories.resolve_revision(root, request.base_revision)
        head = (
            base
            if request.head_revision == request.base_revision
            else self.repositories.resolve_revision(root, request.head_revision)
        )
        return self.analyze_pinned(root, repository_id, base, head, request.limits)

    def analyze_pinned(
        self,
        root: Path,
        repository_id: str,
        base: str,
        head: str,
        limits: AnalysisLimits,
    ) -> SemanticAnalysisResult:
        """Analyze already verified commit IDs from an authorized repository."""
        comparison = self.git_changes.compare_pinned(root, base, head)
        return self.analyze_comparison(root, repository_id, comparison, limits)

    def analyze_comparison(
        self,
        root: Path,
        repository_id: str,
        comparison: RevisionComparison,
        limits: AnalysisLimits,
    ) -> SemanticAnalysisResult:
        """Analyze a comparison produced from the same authorized root."""
        base, head = comparison.base_sha, comparison.head_sha
        scope = ComparisonScope(repository_id, base, head)
        budget = AnalysisBudget()
        files: list[FileAnalysis] = []
        records: list[StructuredChange] = []
        attempted = 0
        for file in comparison.files:
            suffixes = {
                PurePosixPath(path).suffix.casefold()
                for path in (file.old_path, file.new_path)
                if path is not None
            }
            if not suffixes.intersection(SOURCE_EXTENSIONS):
                continue
            if suffixes != {".py"}:
                files.append(
                    _file_result(
                        file,
                        FileAnalysisStatus.SKIPPED,
                        issues=[
                            FileAnalysisIssue(code=AnalysisIssueCode.UNSUPPORTED_LANGUAGE),
                        ],
                    )
                )
                continue
            if attempted >= limits.max_files:
                files.append(
                    _file_result(
                        file,
                        FileAnalysisStatus.SKIPPED,
                        issues=[
                            FileAnalysisIssue(code=AnalysisIssueCode.FILE_LIMIT),
                        ],
                    )
                )
                continue
            attempted += 1
            outcome, changes = self._analyze_file(
                root,
                scope,
                file,
                limits,
                budget,
                limits.max_changes - len(records),
            )
            files.append(outcome)
            records.extend(changes)

        counts = Counter(file.status for file in files)
        skipped = counts[FileAnalysisStatus.SKIPPED]
        partial = counts[FileAnalysisStatus.PARTIAL]
        unsupported = sum(
            any(
                issue.code
                in {AnalysisIssueCode.UNSUPPORTED_LANGUAGE, AnalysisIssueCode.UNSUPPORTED_OBJECT}
                for issue in file.issues
            )
            for file in files
        )
        return SemanticAnalysisResult(
            repository_id=repository_id,
            base_sha=base,
            head_sha=head,
            limits=limits,
            summary=SemanticAnalysisSummary(
                changed_source_files=len(files),
                analyzed_files=len(files) - skipped,
                non_structural_files=counts[FileAnalysisStatus.NON_STRUCTURAL],
                partial_files=partial,
                skipped_files=skipped,
                unsupported_files=unsupported,
                source_bytes_read=budget.source_bytes,
                extracted_symbols=budget.symbols,
                changes=len(records),
                counts_by_type=dict(Counter(record.change_type for record in records)),
                complete=not (skipped or partial),
            ),
            files=files,
            changes=records,
            warnings=[
                "Records describe observed Python syntax. "
                "Runtime behavior and documentation impact are unverified."
            ],
        )
