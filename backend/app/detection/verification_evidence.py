import ast
import json
import re
from collections.abc import Iterable, Iterator
from hashlib import sha256
from itertools import accumulate, groupby
from pathlib import Path

from app.changes.python_parser import PythonAnalysisError, parse_python
from app.ingestion.exceptions import RepositoryError
from app.ingestion.file_classifier import source_lines
from app.ingestion.markdown_parser import markdown_tokens, parse_markdown
from app.ingestion.repository_service import RepositoryService, validate_snapshot_path
from app.schemas.changes import ChangeStatus, DiffLine, FileChange, LineKind, RevisionComparison
from app.schemas.documentation import DocumentationChunk
from app.schemas.repository import SnapshotFile
from app.schemas.semantic_changes import StructuredChange
from app.schemas.verification import (
    ClaimLifecycle,
    DocumentationClaim,
    EvidenceBundle,
    EvidenceReference,
    EvidenceType,
    ModelClaim,
)

MAX_SNAPSHOT_BYTES = 2 * 1024 * 1024
MAX_BLOB_READS = 96
SCALAR = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?!\w|\.\d)")
NON_CLAIM = re.compile(
    r"^\s*(?:ignore\b|disregard\b|pretend\b|output\b|suppose\b|formerly\b|"
    r"for example\b|example\s*:|historical\s*:|recommend(?:ed)?\b)",
    re.IGNORECASE,
)
_SENSITIVE_LOCATOR = re.compile(
    r"(?:^|[./_-])(?:env|secrets?|credentials?|passwd|password|"
    r"api[_-]?key|private[_-]?key|(?:access|auth|api|refresh)[_-]?token)(?:$|[./_-])",
    re.IGNORECASE,
)
_CREDENTIAL_TEXT = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_[\w]{30,}|github_pat_[\w]{45,}|hf_[A-Za-z0-9]{30,}|"
    r"sk-(?:proj-|ant-api03-)?[A-Za-z0-9_-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b|"
    r"\b[a-z][\w+.-]*://[^\s/:@]+:[^\s/@]+@|"
    r"\b(?:password|passwd|api[_-]?key|private[_-]?key|access[_-]?token|secret)\s*[:=]\s*\S",
    re.IGNORECASE,
)


def sensitive_locator(value: str) -> bool:
    return bool(_SENSITIVE_LOCATOR.search(value))


def credential_text(value: str) -> bool:
    return bool(_CREDENTIAL_TEXT.search(value))


def identity(*parts: object) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class SnapshotEvidence:
    """Read exact, bounded evidence from an authorized pair of immutable snapshots."""

    def __init__(
        self,
        repositories: RepositoryService,
        root: Path,
        repository_id: str,
        base_sha: str,
        head_sha: str,
        *,
        max_blob_bytes: int = MAX_SNAPSHOT_BYTES,
    ) -> None:
        self.repositories = repositories
        self.root = root
        self.repository_id = repository_id
        self.base_sha = base_sha
        self.head_sha = head_sha
        self.max_blob_bytes = max_blob_bytes
        self.trees: dict[str, dict[str, SnapshotFile]] = {}
        self.blobs: dict[tuple[str, str], str | None] = {}
        self.remaining = MAX_SNAPSHOT_BYTES
        self.limited = False

    def read(self, sha: str, path: str) -> str | None:
        validate_snapshot_path(path)
        if sha not in {self.base_sha, self.head_sha}:
            raise ValueError("Evidence read outside the authorized commit pair")
        key = sha, path
        if key in self.blobs:
            return self.blobs[key]
        if len(self.blobs) >= MAX_BLOB_READS:
            self.limited = True
            return None
        if sha not in self.trees:
            self.trees[sha] = {f.path: f for f in self.repositories.snapshot_files(self.root, sha)}
        file = self.trees[sha].get(path)
        self.blobs[key] = None
        if file is None or file.size_bytes is None:
            return None
        if file.size_bytes > min(self.remaining, self.max_blob_bytes):
            self.limited = True
            return None
        self.remaining -= file.size_bytes
        _, text = self.repositories.blob_text(
            self.root, file.path, file.object_id, file.mode, file.size_bytes
        )
        self.blobs[key] = text
        return text

    def reference(
        self, sha: str, path: str, start: int, end: int, kind: EvidenceType
    ) -> EvidenceReference:
        text = self.read(sha, path)
        if text is None or not 0 <= start < end <= len(text):
            raise ValueError("Source range is outside verified snapshot evidence")
        content = text[start:end]
        if sensitive_locator(path) or credential_text(content):
            raise ValueError("Credential-bearing evidence is outside verification scope")
        return EvidenceReference(
            evidence_id=identity(self.repository_id, sha, path, start, end, kind, content),
            repository_id=self.repository_id,
            commit_sha=sha,
            path=path,
            start_line=text.count("\n", 0, start) + 1,
            end_line=text.count("\n", 0, end - 1) + 1,
            start_offset=start,
            end_offset=end,
            content=content,
            evidence_type=kind,
        )

    def validate(self, ref: EvidenceReference) -> bool:
        if ref.repository_id != self.repository_id:
            return False
        try:
            return ref == self.reference(
                ref.commit_sha, ref.path, ref.start_offset, ref.end_offset, ref.evidence_type
            )
        except (ValueError, RepositoryError):
            return False


class PinnedEvidence(SnapshotEvidence):
    def __init__(
        self,
        repositories: RepositoryService,
        root: Path,
        repository_id: str,
        comparison: RevisionComparison,
    ) -> None:
        super().__init__(
            repositories, root, repository_id, comparison.base_sha, comparison.head_sha
        )
        self.comparison = comparison
        self.head_files = {f.new_path: f for f in comparison.files if f.new_path is not None}

    def chunk(self, chunk: DocumentationChunk) -> EvidenceReference:
        ref = self.reference(
            chunk.commit_sha,
            chunk.path,
            chunk.start_offset,
            chunk.end_offset,
            EvidenceType.DOCUMENTATION,
        )
        if (
            chunk.repository_id != ref.repository_id
            or chunk.commit_sha != self.comparison.head_sha
            or ref.content != chunk.source_content
            or sha256(ref.content.encode()).hexdigest() != chunk.content_hash
            or (ref.start_line, ref.end_line) != (chunk.start_line, chunk.end_line)
        ):
            raise ValueError("Documentation chunk failed snapshot verification")
        return ref


def quote_positions(text: str, quote: str) -> list[int]:
    positions: list[int] = []
    start = text.find(quote)
    while start != -1 and len(positions) < 2:
        positions.append(start)
        start = text.find(quote, start + 1)
    return positions


def _prose(text: str, start: int, end: int) -> bool:
    first, last = text.count("\n", 0, start), text.count("\n", 0, end - 1)
    return not any(
        token.map is not None and token.map[0] <= last and first < token.map[1]
        for token in markdown_tokens(text)
        if token.type in {"fence", "code_block", "blockquote_open", "heading_open"}
    )


def build_claim(
    reader: PinnedEvidence,
    supplied: EvidenceReference,
    proposal: ModelClaim,
    chunk_id: str | None,
) -> DocumentationClaim | None:
    quote = proposal.quotation
    positions = quote_positions(supplied.content, quote)
    if len(positions) != 1 or quote.strip() != quote or NON_CLAIM.match(quote):
        return None
    start = supplied.start_offset + positions[0]
    end = start + len(quote)
    text = reader.read(supplied.commit_sha, supplied.path)
    if text is None or text[start:end] != quote or not _prose(text, start, end):
        return None
    before = text[text.rfind("\n", 0, start) + 1 : start].rstrip()
    after = text[end:].split("\n", 1)[0].lstrip()
    if (before and before[-1] not in ".!?") or (after and quote[-1] not in ".!?"):
        return None
    ref = reader.reference(
        supplied.commit_sha, supplied.path, start, end, EvidenceType.DOCUMENTATION
    )
    return DocumentationClaim(
        claim_id=identity(ref.evidence_id, proposal.category),
        chunk_id=chunk_id,
        category=proposal.category,
        quotation=ref,
    )


def _line_offsets(text: str) -> tuple[int, ...]:
    return tuple(accumulate(map(len, source_lines(text)), initial=0))


def _paired_edits(file: FileChange) -> Iterator[list[DiffLine]]:
    for hunk in file.hunks:
        for changed, lines in groupby(hunk.lines, lambda line: line.kind != LineKind.CONTEXT):
            if changed:
                yield list(lines)


def align_claim(
    reader: PinnedEvidence, head_claim: DocumentationClaim
) -> tuple[ClaimLifecycle, DocumentationClaim | None, str]:
    ref = head_claim.quotation
    base = reader.comparison.base_sha
    file = reader.head_files.get(ref.path)
    if file is not None and file.status is ChangeStatus.ADDED:
        return ClaimLifecycle.ADDED, None, "The documentation file was introduced at head."
    path = file.old_path if file is not None else ref.path
    if path is None:
        return (
            ClaimLifecycle.UNALIGNED,
            None,
            "There is no confirmed historical file correspondence.",
        )
    old, new = reader.read(base, path), reader.read(ref.commit_sha, ref.path)
    if old is None or new is None:
        return ClaimLifecycle.UNALIGNED, None, "Historical documentation is unavailable."
    prior = quote_positions(old, ref.content)
    current = quote_positions(new, ref.content)
    if len(prior) > 1 or len(current) != 1:
        return ClaimLifecycle.UNALIGNED, None, "The quotation has ambiguous duplicate locations."
    try:
        old_sections = parse_markdown(old).sections
        new_sections = parse_markdown(new).sections
    except ValueError:
        return (
            ClaimLifecycle.UNALIGNED,
            None,
            "The historical Markdown sections could not be mapped.",
        )

    def heading_matches(old_start: int, old_end: int) -> bool:
        source = next((s for s in old_sections if s.start <= old_start < old_end <= s.end), None)
        target = next(
            (s for s in new_sections if s.start <= ref.start_offset < ref.end_offset <= s.end), None
        )
        return (
            source is not None and target is not None and source.heading_path == target.heading_path
        )

    if prior and (old == new or heading_matches(prior[0], prior[0] + len(ref.content))):
        before = reader.reference(
            base, path, prior[0], prior[0] + len(ref.content), EvidenceType.DOCUMENTATION
        )
        previous = build_claim(
            reader, before, ModelClaim(quotation=before.content, category=head_claim.category), None
        )
        if previous is not None:
            return (
                ClaimLifecycle.UNCHANGED,
                previous,
                "The exact unique quotation matches in the corresponding historical section.",
            )
    if not prior and file is not None and ref.start_line == ref.end_line:
        offsets = _line_offsets(old)
        for group in _paired_edits(file):
            added = [line for line in group if line.kind == LineKind.ADDED]
            removed = [line for line in group if line.kind == LineKind.REMOVED]
            if not any(
                line.new_line == ref.start_line and line.text.strip() == ref.content
                for line in added
            ):
                continue
            if not removed:
                return ClaimLifecycle.ADDED, None, "A pure insertion contains the entire quotation."
            if len(added) != 1 or len(removed) != 1:
                break
            line = removed[0]
            quotation = line.text.strip()
            if (
                line.old_line is None
                or not 1 <= line.old_line < len(offsets)
                or SCALAR.sub("#", quotation) != SCALAR.sub("#", ref.content)
                or len(quote_positions(old, quotation)) != 1
            ):
                break
            (index,) = quote_positions(old, quotation)
            end = index + len(quotation)
            if offsets[line.old_line - 1] <= index < end <= offsets[
                line.old_line
            ] and heading_matches(index, end):
                before = reader.reference(base, path, index, end, EvidenceType.DOCUMENTATION)
                previous = build_claim(
                    reader,
                    before,
                    ModelClaim(quotation=quotation, category=head_claim.category),
                    None,
                )
                if previous is not None:
                    return (
                        ClaimLifecycle.MODIFIED,
                        previous,
                        "A unique same-heading one-line replacement changes only numeric values.",
                    )
            break
    return (
        ClaimLifecycle.UNALIGNED,
        None,
        "No conservative historical quotation alignment was found.",
    )


def removed_fragments(reader: PinnedEvidence, head_path: str) -> Iterator[EvidenceReference]:
    file = reader.head_files.get(head_path)
    if file is None or file.old_path is None:
        return
    base = reader.comparison.base_sha
    old = reader.read(base, file.old_path)
    if old is None:
        return
    offsets = _line_offsets(old)
    for group in _paired_edits(file):
        if not group or any(line.kind != LineKind.REMOVED for line in group):
            continue
        first, last = group[0].old_line, group[-1].old_line
        if first is not None and last is not None and 1 <= first <= last < len(offsets):
            yield reader.reference(
                base, file.old_path, offsets[first - 1], offsets[last], EvidenceType.DOCUMENTATION
            )


def _source_offsets(text: str, line: int, byte_column: int) -> int:
    offsets = _line_offsets(text)
    if not 1 <= line < len(offsets):
        raise ValueError("AST evidence line exceeds the snapshot")
    start, end = offsets[line - 1 : line + 1]
    raw = text[start:end].encode()
    if not 0 <= byte_column <= len(raw):
        raise ValueError("AST evidence column exceeds the snapshot")
    return start + len(raw[:byte_column].decode())


def source_bundle(
    reader: PinnedEvidence,
    change: StructuredChange,
    claim: DocumentationClaim,
    *,
    base_side: bool,
    byte_limit: int,
) -> EvidenceBundle:
    comparison = reader.comparison
    sha = comparison.base_sha if base_side else comparison.head_sha
    side = change.old_evidence if base_side else change.new_evidence
    result = EvidenceBundle(claim_id=claim.claim_id, commit_sha=sha, source=[], limitations=[])
    if (
        (change.repository_id, change.base_sha, change.head_sha)
        != (reader.repository_id, comparison.base_sha, comparison.head_sha)
        or not reader.validate(claim.quotation)
        or claim.quotation.commit_sha != sha
    ):
        raise ValueError("Claim or source change is outside the verification snapshot")
    if side is None or side.commit_sha != sha:
        result.limitations.append("The selected change has no source span in this revision.")
        return result
    text = reader.read(sha, side.path)
    if text is None:
        result.limitations.append("The selected source blob is unavailable.")
        return result
    try:
        start = _source_offsets(text, side.start_line, side.start_byte_column)
        end = _source_offsets(text, side.end_line, side.end_byte_column)
        ref = reader.reference(sha, side.path, start, end, EvidenceType.SOURCE)
        if sha256(ref.content.encode()).hexdigest() != side.content_hash or (
            side.excerpt is not None and side.excerpt != ref.content
        ):
            raise ValueError("The AST span does not reproduce the recorded excerpt")
    except (ValueError, UnicodeDecodeError):
        result.limitations.append("The AST span does not match the committed source.")
        return result

    def extras() -> Iterable[EvidenceReference]:
        offsets = _line_offsets(text)
        try:
            tree = parse_python(text.encode(), 12000).tree
        except PythonAnalysisError:
            tree = None
        if tree is not None and change.parent_scope is None and change.symbol.isidentifier():
            uses = sorted(
                {
                    node.lineno
                    for function in tree.body
                    if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
                    if not any(
                        (isinstance(n, ast.arg) and n.arg == change.symbol)
                        or (
                            isinstance(n, ast.Name)
                            and isinstance(n.ctx, ast.Store)
                            and n.id == change.symbol
                        )
                        for n in ast.walk(function)
                    )
                    for statement in ast.walk(function)
                    if isinstance(statement, ast.Return)
                    for node in ast.walk(statement)
                    if isinstance(node, ast.Name)
                    and isinstance(node.ctx, ast.Load)
                    and node.id == change.symbol
                    and not side.start_line <= node.lineno <= side.end_line
                }
            )
            for usage_line in uses[:2]:
                left, right = max(0, usage_line - 2), min(len(offsets) - 1, usage_line + 1)
                yield reader.reference(
                    sha, side.path, offsets[left], offsets[right], EvidenceType.USAGE
                )
        for file in comparison.files:
            if (file.old_path if base_side else file.new_path) != side.path:
                continue
            count = 0
            for hunk_ref in change.hunks:
                for line in file.hunks[hunk_ref.index - 1].lines:
                    number = line.old_line if base_side else line.new_line
                    kind = LineKind.REMOVED if base_side else LineKind.ADDED
                    if line.kind == kind and number is not None and 1 <= number < len(offsets):
                        left, right = offsets[number - 1 : number + 1]
                        if text[left:right].rstrip("\r\n") == line.text.rstrip("\r\n"):
                            yield reader.reference(sha, side.path, left, right, EvidenceType.DIFF)
                            count += 1
                            if count == 3:
                                break
                if count == 3:
                    break
            break
        left, right = max(0, side.start_line - 4), min(len(offsets) - 1, side.end_line + 3)
        yield reader.reference(sha, side.path, offsets[left], offsets[right], EvidenceType.CONTEXT)

    if len(ref.content.encode()) > byte_limit:
        result.limitations.append("The primary AST excerpt exceeds the evidence byte limit.")
        return result
    consumed = 0
    for item in _primary_and_extras(ref, extras()):
        length = len(item.content.encode())
        if consumed + length <= byte_limit:
            result.source.append(item)
            consumed += length
        elif not result.limitations:
            result.limitations.append(
                "The evidence byte limit omitted one or more source excerpts."
            )
    return result


def _primary_and_extras(
    ref: EvidenceReference, extras: Iterable[EvidenceReference]
) -> Iterator[EvidenceReference]:
    yield ref
    yield from extras
