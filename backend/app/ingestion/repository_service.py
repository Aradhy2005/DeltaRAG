import os
import re
import stat
from collections.abc import Iterator, Mapping
from pathlib import Path, PureWindowsPath

from app.ingestion.exceptions import (
    GitOutputError,
    InvalidRevision,
    InvalidSnapshotPath,
    RepositoryLimitExceeded,
    RepositoryUnavailable,
    RevisionNotFound,
    SnapshotFileNotFound,
    UnknownRepository,
)
from app.ingestion.file_classifier import classify_file, source_lines, utf8_text
from app.ingestion.git_client import GitClient, decode_git, object_id
from app.schemas.repository import (
    MAX_FILE_BYTES,
    MAX_HISTORY,
    MAX_PAGE_SIZE,
    MAX_RANGE_LINES,
    CommitHistory,
    CommitInfo,
    ContentStatus,
    FileCategory,
    ObjectKind,
    RepositoryInfo,
    RepositoryReference,
    SnapshotContent,
    SnapshotFile,
    SnapshotPage,
)

MODES = {
    "100644": ObjectKind.FILE,
    "100755": ObjectKind.FILE,
    "120000": ObjectKind.SYMLINK,
    "160000": ObjectKind.SUBMODULE,
}
REF_PREFIXES = ("refs/heads/", "refs/tags/")
HEX_PREFIX = re.compile(r"[0-9a-fA-F]{4,64}")
METADATA_ENTRY_LIMIT = 100_000


def validate_snapshot_path(path: str) -> None:
    if (
        not path
        or len(path) > 4096
        or "\0" in path
        or "\\" in path
        or PureWindowsPath(path).drive
        or any(part in {"", ".", "..", ".git"} for part in path.lower().split("/"))
    ):
        raise InvalidSnapshotPath("A Git repository-relative file path is required")


def _validate_metadata(path: Path) -> None:
    def inaccessible(error: OSError) -> None:
        raise error

    count = 0
    for directory, subdirs, files in os.walk(path, onerror=inaccessible):
        for name in subdirs + files:
            entry = Path(directory, name)
            details = entry.lstat()
            if (
                not (stat.S_ISDIR(details.st_mode) or stat.S_ISREG(details.st_mode))
                or getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise RepositoryUnavailable("Git metadata contains unsupported indirection")
            count += 1
            if count > METADATA_ENTRY_LIMIT:
                raise RepositoryLimitExceeded("Git metadata exceeds the entry limit")

    for name in (
        "commondir",
        "info/grafts",
        "objects/info/alternates",
        "objects/info/http-alternates",
    ):
        if (path / name).exists():
            raise RepositoryUnavailable("Git metadata contains unsupported indirection")


class RepositoryService:
    def __init__(self, repositories: Mapping[str, Path], git: GitClient | None = None) -> None:
        self.repositories = dict(repositories)
        self.git = git if git is not None else GitClient()

    def list_repositories(self) -> list[RepositoryReference]:
        return [
            RepositoryReference(repository_id=key, name=path.name or key)
            for key, path in sorted(self.repositories.items())
        ]

    def open(self, repository_id: str) -> Path:
        configured = self.repositories.get(repository_id)
        if configured is None:
            raise UnknownRepository("Repository ID is not configured")
        try:
            root = configured.resolve(strict=True)
            if (
                not configured.is_absolute()
                or configured != root
                or str(root).startswith("\\\\")
                or not root.is_dir()
            ):
                raise RepositoryUnavailable("Configured repository path is invalid or indirect")
            metadata = root / ".git"
            if not metadata.is_dir() or metadata.resolve(strict=True) != metadata:
                raise RepositoryUnavailable(
                    "An ordinary local repository with a .git directory is required"
                )
            _validate_metadata(metadata)
        except (OSError, RuntimeError) as exc:
            raise RepositoryUnavailable("Configured repository is inaccessible") from exc

        config = self.git.output(
            root,
            "config",
            "--file",
            str(metadata / "config"),
            "--no-includes",
            "--null",
            "--list",
        )
        for entry in decode_git(config).split("\0"):
            key = entry.partition("\n")[0].lower()
            if key.startswith(("include.", "includeif.")) or key in {
                "core.worktree",
                "extensions.worktreeconfig",
                "extensions.partialclone",
                "diff.orderfile",
            }:
                raise RepositoryUnavailable("Repository uses unsupported Git configuration")
        if self.git.output(root, "rev-parse", "--is-inside-work-tree").strip() != b"true":
            raise RepositoryUnavailable("Configured directory is not an ordinary Git working tree")
        return root

    def _head(self, root: Path) -> str | None:
        output = self.git.read(
            root,
            "rev-parse",
            ("--verify", "--quiet", "--end-of-options", "HEAD^{commit}"),
            missing_codes=(1,),
        )
        return object_id(decode_git(output).strip()) if output is not None else None

    def information(self, repository_id: str) -> RepositoryInfo:
        root = self.open(repository_id)
        branch = self.git.read(root, "symbolic-ref", ("--quiet", "HEAD"), missing_codes=(1,))
        head = self._head(root)
        return RepositoryInfo(
            repository_id=repository_id,
            name=root.name or repository_id,
            head_sha=head,
            branch=decode_git(branch).rstrip("\n").removeprefix("refs/heads/") if branch else None,
            detached=branch is None and head is not None,
            has_history=head is not None,
        )

    def resolve_revision(self, root: Path, revision: str) -> str:
        if revision == "HEAD":
            if (head := self._head(root)) is None:
                raise RevisionNotFound("HEAD has no commit")
            return head

        if not revision or len(revision) > 255 or revision.startswith("-") or "\0" in revision:
            raise InvalidRevision("A branch, tag or commit identifier is required")
        refs: tuple[str, ...]
        if revision.startswith("refs/"):
            if not revision.startswith(REF_PREFIXES):
                raise InvalidRevision("Only local branch and tag refs are supported")
            refs = (revision,)
        else:
            refs = tuple(prefix + revision for prefix in REF_PREFIXES)

        if self.git.read(root, "check-ref-format", (refs[0],), missing_codes=(1,)) is None:
            raise InvalidRevision("A branch, tag or commit identifier is required")
        output = self.git.output(root, "for-each-ref", "--format=%(refname)%00%(objectname)", *refs)
        candidates = []
        entries = decode_git(output).split("\n")
        if entries.pop():
            raise GitOutputError("Git returned incomplete reference data")
        for entry in entries:
            ref, separator, oid = entry.partition("\0")
            if not separator:
                raise GitOutputError("Git returned malformed reference data")
            if ref in refs:
                candidates.append(object_id(oid))

        if not revision.startswith("refs/") and HEX_PREFIX.fullmatch(revision):
            objects = self.git.output(root, "rev-parse", f"--disambiguate={revision.lower()}")
            candidates.extend(object_id(value) for value in decode_git(objects).splitlines())

        if len(candidates) > 1:
            raise InvalidRevision("Revision is ambiguous. Use a full object ID or qualified ref")
        if not candidates:
            raise RevisionNotFound("Revision was not found")
        commit = self.git.read(
            root,
            "rev-parse",
            ("--verify", "--quiet", "--end-of-options", candidates[0] + "^{commit}"),
            missing_codes=(1,),
        )
        if commit is None:
            raise RevisionNotFound("Revision does not resolve to an available commit")
        return object_id(decode_git(commit).strip())

    def history(self, repository_id: str, revision: str, limit: int) -> CommitHistory:
        if not 1 <= limit <= MAX_HISTORY:
            raise RepositoryLimitExceeded("Commit history limit is out of range")
        root = self.open(repository_id)
        sha = self._head(root) if revision == "HEAD" else self.resolve_revision(root, revision)
        if sha is None:
            return CommitHistory(commit_sha=None, commits=[])

        raw = self.git.output(
            root,
            "log",
            "-z",
            "--no-notes",
            "--no-show-signature",
            "--encoding=UTF-8",
            "--format=%H%x00%P%x00%cI%x00%s",
            f"--max-count={limit}",
            sha,
            "--",
        )
        fields = decode_git(raw).split("\0")
        if fields.pop() or len(fields) % 4:
            raise GitOutputError("Git returned malformed commit history")
        return CommitHistory(
            commit_sha=sha,
            commits=[
                CommitInfo.model_validate(
                    {
                        "sha": object_id(commit),
                        "short_sha": commit[:12],
                        "parents": [object_id(p) for p in parents.split()],
                        "subject": subject,
                        "timestamp": timestamp,
                    }
                )
                for commit, parents, timestamp, subject in zip(
                    fields[::4],
                    fields[1::4],
                    fields[2::4],
                    fields[3::4],
                    strict=True,
                )
            ],
        )

    def snapshot_files(self, root: Path, sha: str) -> Iterator[SnapshotFile]:
        """Enumerate the complete tree for an already authorized root and pinned commit."""
        raw = self.git.output(root, "ls-tree", "-rz", "--full-tree", "--long", object_id(sha), "--")
        entries = decode_git(raw).split("\0")
        if entries.pop():
            raise GitOutputError("Git returned an incomplete snapshot listing")
        for entry in entries:
            header, separator, path = entry.partition("\t")
            columns = header.split()
            if not separator or len(columns) != 4:
                raise GitOutputError("Git returned malformed snapshot metadata")
            mode, _, oid, size = columns
            yield SnapshotFile(
                path=path,
                object_id=object_id(oid),
                mode=mode,
                kind=MODES.get(mode, ObjectKind.UNSUPPORTED),
                category=classify_file(path),
                size_bytes=None if size == "-" else int(size),
            )

    def files(self, repository_id: str, revision: str, offset: int, limit: int) -> SnapshotPage:
        if offset < 0 or not 1 <= limit <= MAX_PAGE_SIZE:
            raise RepositoryLimitExceeded("Snapshot page limits are out of range")
        root = self.open(repository_id)
        sha = self.resolve_revision(root, revision)
        files: list[SnapshotFile] = []
        next_offset = None
        for index, file in enumerate(self.snapshot_files(root, sha)):
            if index < offset:
                continue
            if len(files) == limit:
                next_offset = index
                break
            files.append(file)
        return SnapshotPage(commit_sha=sha, files=files, next_offset=next_offset)

    def blob_text(
        self,
        root: Path,
        path: str,
        oid: str,
        mode: str,
        size: int | None = None,
    ) -> tuple[ContentStatus, str | None]:
        if classify_file(path) == FileCategory.BINARY:
            status = self._blob_status(root, oid, mode, size)
            return (ContentStatus.BINARY if status == ContentStatus.TEXT else status), None
        status, raw = self.blob_bytes(root, oid, mode, size)
        if raw is None:
            return status, None
        text = utf8_text(raw)
        if text is None:
            return ContentStatus.BINARY, None
        return ContentStatus.TEXT, text

    def blob_size(self, root: Path, oid: str) -> int:
        return int(self.git.output(root, "cat-file", "-s", object_id(oid)))

    def blob_bytes(
        self,
        root: Path,
        oid: str,
        mode: str,
        size: int | None = None,
    ) -> tuple[ContentStatus, bytes | None]:
        """Read a regular, size-bounded blob from an authorized Git object store."""
        status = self._blob_status(root, oid, mode, size)
        if status != ContentStatus.TEXT:
            return status, None
        return status, self.git.output(root, "cat-file", "blob", oid)

    def _blob_status(self, root: Path, oid: str, mode: str, size: int | None) -> ContentStatus:
        if MODES.get(mode) != ObjectKind.FILE:
            return ContentStatus.UNSUPPORTED
        oid = object_id(oid)
        if size is None:
            size = self.blob_size(root, oid)
        if size > MAX_FILE_BYTES:
            return ContentStatus.TOO_LARGE
        return ContentStatus.TEXT

    def file(
        self,
        repository_id: str,
        revision: str,
        path: str,
        start_line: int | None = None,
        end_line: int | None = None,
    ) -> SnapshotContent:
        validate_snapshot_path(path)
        start = start_line if start_line is not None else 1
        if start < 1 or (end_line is not None and not start <= end_line < start + MAX_RANGE_LINES):
            raise InvalidSnapshotPath("Invalid line range or more than 1000 requested lines")
        root = self.open(repository_id)
        sha = self.resolve_revision(root, revision)
        file = next((entry for entry in self.snapshot_files(root, sha) if entry.path == path), None)
        if file is None:
            raise SnapshotFileNotFound("File was not found in the requested snapshot")
        status, text = self.blob_text(root, file.path, file.object_id, file.mode, file.size_bytes)
        if text is None:
            if status == ContentStatus.BINARY:
                file.category = FileCategory.BINARY
            return SnapshotContent(commit_sha=sha, file=file, status=status)
        lines = source_lines(text)
        end = end_line if end_line is not None else len(lines)
        if (start_line is not None or end_line is not None) and not start <= end <= len(lines):
            raise InvalidSnapshotPath("Requested line range is outside the file")
        if start_line is not None and end - start + 1 > MAX_RANGE_LINES:
            raise InvalidSnapshotPath("Line range exceeds 1000 lines")
        return SnapshotContent(
            commit_sha=sha,
            file=file,
            status=status,
            content="".join(lines[start - 1 : end]),
            start_line=start if lines else None,
            end_line=end if lines else None,
            total_lines=len(lines),
        )
