from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.changes.diff_parser import NO_NEWLINE, parse_patch
from app.ingestion.exceptions import GitOutputError, RepositoryLimitExceeded
from app.ingestion.file_classifier import classify_file, source_lines
from app.ingestion.git_client import decode_git, object_id
from app.ingestion.repository_service import RepositoryService
from app.schemas.changes import (
    ChangeStatus,
    ChangeSummary,
    DiffStatus,
    FileChange,
    LineKind,
    RevisionComparison,
)
from app.schemas.repository import MAX_FILE_BYTES, ContentStatus, FileCategory

MAX_CHANGED_PATHS = 200
MAX_PATCH_BYTES = 512 * 1024
MAX_DIFF_LINES = 10_000
RENAME_THRESHOLD = 50
MAX_RENAME_BYTES = 8 * 1024 * 1024
CHANGE_CODES = {
    "A": ChangeStatus.ADDED,
    "M": ChangeStatus.MODIFIED,
    "D": ChangeStatus.DELETED,
    "R": ChangeStatus.RENAMED,
    "T": ChangeStatus.TYPE_CHANGED,
}


@dataclass(frozen=True)
class TreeChange:
    status: ChangeStatus
    old_path: str | None
    new_path: str | None
    old_mode: str
    new_mode: str
    old_oid: str
    new_oid: str
    similarity: int | None


def _tree_changes(raw: bytes) -> Iterator[TreeChange]:
    fields = decode_git(raw).split("\0")
    if fields.pop():
        raise GitOutputError("Git returned an incomplete change list")
    index = 0
    while index < len(fields):
        metadata = fields[index].split()
        if len(metadata) != 5 or not metadata[0].startswith(":") or index + 1 >= len(fields):
            raise GitOutputError("Git returned malformed change metadata")
        old_mode, new_mode, old_oid, new_oid, code = metadata
        status = CHANGE_CODES.get(code[:1])
        if status is None:
            raise GitOutputError("Git returned an unsupported change status")
        path = fields[index + 1]
        old_path = None if status == ChangeStatus.ADDED else path
        new_path = None if status == ChangeStatus.DELETED else path
        index += 2
        similarity = None
        if status == ChangeStatus.RENAMED:
            if index >= len(fields) or not code[1:].isdigit():
                raise GitOutputError("Git returned malformed rename metadata")
            new_path = fields[index]
            similarity = int(code[1:])
            if not 0 <= similarity <= 100:
                raise GitOutputError("Git returned an invalid rename score")
            index += 1
        yield TreeChange(
            status,
            old_path,
            new_path,
            old_mode[1:],
            new_mode,
            object_id(old_oid),
            object_id(new_oid),
            similarity,
        )


def _single_sided_patch(text: str, *, added: bool) -> str:
    lines = source_lines(text)
    if not lines:
        return ""
    active_range = f"1,{len(lines)}"
    old, new = ("0,0", active_range) if added else (active_range, "0,0")
    prefix = "+" if added else "-"
    patch = f"@@ -{old} +{new} @@\n" + "".join(prefix + line for line in lines)
    if not lines[-1].endswith("\n"):
        patch += f"\n{NO_NEWLINE}\n"
    return patch


class ChangeService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories

    def compare(
        self, repository_id: str, base_revision: str, head_revision: str
    ) -> RevisionComparison:
        root = self.repositories.open(repository_id)
        base = self.repositories.resolve_revision(root, base_revision)
        head = (
            base
            if head_revision == base_revision
            else self.repositories.resolve_revision(
                root,
                head_revision,
            )
        )
        return self.compare_pinned(root, base, head)

    def compare_pinned(self, root: Path, base: str, head: str) -> RevisionComparison:
        """Compare already verified commit IDs in an authorized repository."""
        changes, rename_threshold = self.tree_changes_pinned(root, base, head)
        bytes_left, lines_left = MAX_PATCH_BYTES, MAX_DIFF_LINES
        files = []
        for change in changes:
            file, patch_bytes, patch_lines = self._file_change(root, change, bytes_left, lines_left)
            files.append(file)
            bytes_left -= patch_bytes
            lines_left -= patch_lines

        return RevisionComparison(
            base_sha=base,
            head_sha=head,
            rename_threshold=rename_threshold,
            files=files,
            summary=ChangeSummary(
                files_changed=len(files),
                files_with_line_counts=sum(file.added_lines is not None for file in files),
                added_lines=sum(file.added_lines or 0 for file in files),
                removed_lines=sum(file.removed_lines or 0 for file in files),
                by_status=dict(Counter(file.status for file in files)),
            ),
        )

    def tree_changes_pinned(self, root: Path, base: str, head: str) -> tuple[list[TreeChange], int]:
        """Resolve bounded tree changes and renames without generating content patches."""
        base, head = object_id(base), object_id(head)
        git = self.repositories.git
        options = (
            "-r",
            "--raw",
            "-z",
            "--no-commit-id",
            "--no-abbrev",
            "--no-ext-diff",
            "--no-textconv",
            "--ignore-submodules=none",
        )
        raw = git.output(root, "diff-tree", *options, "--no-renames", base, head, "--")
        if raw.count(b"\0") // 2 > MAX_CHANGED_PATHS:
            raise RepositoryLimitExceeded("Comparison exceeds the limit of 200 changed paths")
        changes = list(_tree_changes(raw))
        rename_threshold = RENAME_THRESHOLD
        statuses = {change.status for change in changes}
        if ChangeStatus.ADDED in statuses and ChangeStatus.DELETED in statuses:
            rename_threshold = self._rename_threshold(root, changes)
            raw = git.output(
                root,
                "diff-tree",
                *options,
                f"--find-renames={rename_threshold}%",
                f"-l{MAX_CHANGED_PATHS}",
                base,
                head,
                "--",
            )
            changes = list(_tree_changes(raw))

        return changes, rename_threshold

    def _rename_threshold(self, root: Path, changes: list[TreeChange]) -> int:
        # Exact matching uses object IDs. Bound the input to Git's inexact matching.
        candidates = {
            oid
            for change in changes
            for mode, oid in ((change.old_mode, change.old_oid), (change.new_mode, change.new_oid))
            if change.status in {ChangeStatus.ADDED, ChangeStatus.DELETED}
            and mode in {"100644", "100755"}
        }
        remaining = MAX_RENAME_BYTES
        for oid in sorted(candidates):
            size = int(self.repositories.git.output(root, "cat-file", "-s", oid))
            remaining -= size
            if size > MAX_FILE_BYTES or remaining < 0:
                return 100
        return RENAME_THRESHOLD

    def _file_change(
        self,
        root: Path,
        change: TreeChange,
        bytes_left: int,
        lines_left: int,
    ) -> tuple[FileChange, int, int]:
        path = change.new_path if change.new_path is not None else change.old_path
        assert path is not None
        file = FileChange(
            status=change.status,
            old_path=change.old_path,
            new_path=change.new_path,
            old_mode=change.old_mode if change.old_path is not None else None,
            new_mode=change.new_mode if change.new_path is not None else None,
            old_object_id=change.old_oid if change.old_path is not None else None,
            new_object_id=change.new_oid if change.new_path is not None else None,
            category=classify_file(path),
            similarity=change.similarity,
            diff_status=DiffStatus.NO_TEXT_CHANGE,
        )

        sides = []
        for side_path, oid, mode in (
            (change.old_path, change.old_oid, change.old_mode),
            (change.new_path, change.new_oid, change.new_mode),
        ):
            if side_path is None:
                continue
            status, content = self.repositories.blob_text(root, side_path, oid, mode)
            if status != ContentStatus.TEXT:
                file.diff_status = DiffStatus(status.value)
                if status == ContentStatus.BINARY:
                    file.category = FileCategory.BINARY
                return file, 0, 0
            assert content is not None
            sides.append(content)

        try:
            if len(sides) == 1:
                patch = _single_sided_patch(sides[0], added=change.old_path is None)
            elif change.old_oid == change.new_oid:
                patch = ""
            else:
                raw = self.repositories.git.output(
                    root,
                    "diff",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--no-color",
                    "--text",
                    "--no-indent-heuristic",
                    "--diff-algorithm=myers",
                    "--unified=3",
                    "--inter-hunk-context=0",
                    "--output-indicator-new=+",
                    "--output-indicator-old=-",
                    "--output-indicator-context= ",
                    change.old_oid,
                    change.new_oid,
                    "--",
                )
                patch = decode_git(raw)
        except RepositoryLimitExceeded:
            file.diff_status = DiffStatus.BUDGET_EXCEEDED
            return file, 0, 0

        patch_bytes, patch_lines = len(patch.encode("utf-8")), patch.count("\n")
        if patch_bytes > bytes_left or patch_lines > lines_left:
            file.diff_status = DiffStatus.BUDGET_EXCEEDED
            return file, 0, 0
        file.hunks = parse_patch(patch)
        file.diff_status = DiffStatus.AVAILABLE if file.hunks else DiffStatus.NO_TEXT_CHANGE
        file.added_lines = sum(line.kind == LineKind.ADDED for h in file.hunks for line in h.lines)
        file.removed_lines = sum(
            line.kind == LineKind.REMOVED for h in file.hunks for line in h.lines
        )
        return file, patch_bytes, patch_lines
