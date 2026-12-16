import json
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import islice
from pathlib import Path, PurePosixPath

from app.ingestion.chunker import chunk_spans
from app.ingestion.exceptions import InvalidSnapshotPath
from app.ingestion.markdown_parser import MarkdownStructureLimit, UnmappedMarkdown, parse_markdown
from app.ingestion.repository_service import RepositoryService, validate_snapshot_path
from app.schemas.documentation import (
    DocumentationChunk,
    DocumentationIngestionRequest,
    DocumentationIngestionResult,
    DocumentationSection,
    IngestionSummary,
    SkippedDocument,
    SkipReason,
)
from app.schemas.repository import ContentStatus, FileCategory, ObjectKind, SnapshotFile

SUPPORTED_SUFFIXES = {".md", ".markdown"}
UNSUPPORTED_SUFFIXES = {".pdf", ".doc", ".docx", ".htm", ".html", ".mdx", ".rst", ".adoc"}
RESOURCE_SKIPS = {
    SkipReason.FILE_SIZE_LIMIT,
    SkipReason.DOCUMENT_LIMIT,
    SkipReason.SOURCE_BYTES_LIMIT,
    SkipReason.CHUNK_LIMIT,
    SkipReason.PROVENANCE_UNAVAILABLE,
    SkipReason.STRUCTURE_LIMIT,
}
MAX_SKIP_DETAILS = 50
MAX_INGESTION_SECTIONS = 2048


def _fingerprint(*parts: object) -> str:
    encoded = json.dumps(parts, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EvidenceSource:
    repository_id: str
    commit_sha: str
    path: str
    content: str
    line_offsets: tuple[int, ...]

    def evidence(
        self,
        start: int,
        end: int,
        headings: tuple[str, ...],
        ordinal: int,
    ) -> dict[str, str | int | tuple[str, ...] | None]:
        excerpt = self.content[start:end]
        return {
            "repository_id": self.repository_id,
            "commit_sha": self.commit_sha,
            "path": self.path,
            "heading": headings[-1] if headings else None,
            "heading_path": headings,
            "start_line": bisect_right(self.line_offsets, start),
            "end_line": bisect_right(self.line_offsets, end - 1),
            "start_offset": start,
            "end_offset": end,
            "source_content": excerpt,
            "content_hash": sha256(excerpt.encode("utf-8")).hexdigest(),
            "ordinal": ordinal,
        }


def _discovery(file: SnapshotFile, excluded: set[str]) -> tuple[bool, SkipReason | None]:
    path = PurePosixPath(file.path.casefold())
    supported = path.suffix in SUPPORTED_SUFFIXES or path.name == "readme"
    if not supported and (
        path.suffix not in UNSUPPORTED_SUFFIXES and file.category != FileCategory.DOCUMENTATION
    ):
        return False, None
    if excluded.intersection(path.parts[:-1]):
        return True, SkipReason.EXCLUDED_DIRECTORY
    if not supported:
        return True, SkipReason.UNSUPPORTED_FORMAT
    if file.kind != ObjectKind.FILE or file.size_bytes is None:
        return True, SkipReason.UNSUPPORTED_OBJECT
    try:
        validate_snapshot_path(file.path)
    except InvalidSnapshotPath:
        return True, SkipReason.PROVENANCE_UNAVAILABLE
    return True, None


class DocumentationService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories

    def ingest(
        self,
        repository_id: str,
        request: DocumentationIngestionRequest,
    ) -> DocumentationIngestionResult:
        root = self.repositories.open(repository_id)
        sha = self.repositories.resolve_revision(root, request.revision)
        return self.ingest_pinned(root, repository_id, sha, request)

    def ingest_pinned(
        self,
        root: Path,
        repository_id: str,
        sha: str,
        request: DocumentationIngestionRequest,
    ) -> DocumentationIngestionResult:
        """Ingest an already verified commit from an authorized repository."""
        excluded = {name.casefold() for name in request.excluded_directories}
        chunking_id = _fingerprint("chunking-v1", request.strategy, request.chunking.model_dump())
        limits = request.limits
        discovered = attempted = processed = source_bytes = 0
        sections: list[DocumentationSection] = []
        chunks: list[DocumentationChunk] = []
        skip_counts: Counter[SkipReason] = Counter()
        skipped: list[SkippedDocument] = []

        def skip(file: SnapshotFile, reason: SkipReason) -> None:
            skip_counts[reason] += 1
            if len(skipped) < MAX_SKIP_DETAILS:
                skipped.append(SkippedDocument(path=file.path, reason=reason))

        for file in self.repositories.snapshot_files(root, sha):
            candidate, reason = _discovery(file, excluded)
            if not candidate:
                continue
            discovered += 1
            if reason is not None:
                skip(file, reason)
                continue
            if attempted >= limits.max_documents:
                skip(file, SkipReason.DOCUMENT_LIMIT)
                continue
            assert file.size_bytes is not None
            if file.size_bytes > limits.max_file_bytes:
                skip(file, SkipReason.FILE_SIZE_LIMIT)
                continue
            if file.size_bytes > limits.max_source_bytes - source_bytes:
                skip(file, SkipReason.SOURCE_BYTES_LIMIT)
                continue
            remaining_chunks = limits.max_chunks - len(chunks)
            if not remaining_chunks:
                skip(file, SkipReason.CHUNK_LIMIT)
                continue

            attempted += 1
            status, content = self.repositories.blob_text(
                root,
                file.path,
                file.object_id,
                file.mode,
                file.size_bytes,
            )
            source_bytes += file.size_bytes
            if content is None:
                skip(
                    file,
                    {
                        ContentStatus.BINARY: SkipReason.BINARY_CONTENT,
                        ContentStatus.TOO_LARGE: SkipReason.FILE_SIZE_LIMIT,
                        ContentStatus.UNSUPPORTED: SkipReason.UNSUPPORTED_OBJECT,
                    }[status],
                )
                continue
            try:
                parsed = parse_markdown(content)
            except UnmappedMarkdown:
                skip(file, SkipReason.PROVENANCE_UNAVAILABLE)
                continue
            except MarkdownStructureLimit:
                skip(file, SkipReason.STRUCTURE_LIMIT)
                continue

            if not parsed.sections:
                skip(file, SkipReason.EMPTY_DOCUMENT)
                continue
            if len(sections) + len(parsed.sections) > MAX_INGESTION_SECTIONS:
                skip(file, SkipReason.STRUCTURE_LIMIT)
                continue

            spans = list(
                islice(
                    chunk_spans(content, parsed, request.strategy, request.chunking),
                    remaining_chunks + 1,
                )
            )
            if len(spans) > remaining_chunks:
                skip(file, SkipReason.CHUNK_LIMIT)
                continue

            source = EvidenceSource(repository_id, sha, file.path, content, parsed.line_offsets)
            for ordinal, section in enumerate(parsed.sections, start=1):
                evidence = source.evidence(
                    section.start, section.end, section.heading_path, ordinal
                )
                identifier = _fingerprint(
                    "section-v1",
                    repository_id,
                    sha,
                    file.path,
                    section.start,
                    section.end,
                    evidence["content_hash"],
                )
                sections.append(
                    DocumentationSection.model_validate(
                        evidence
                        | {
                            "section_id": identifier,
                        }
                    )
                )

            for ordinal, span in enumerate(spans, start=1):
                evidence = source.evidence(span.start, span.end, span.heading_path, ordinal)
                location_id = _fingerprint(
                    "location-v1",
                    repository_id,
                    file.path,
                    span.heading_path,
                    span.start,
                    span.end,
                )
                chunk_id = _fingerprint(
                    "chunk-v1",
                    sha,
                    location_id,
                    chunking_id,
                    ordinal,
                    evidence["content_hash"],
                )
                heading = " > ".join(span.heading_path) or "(no heading)"
                excerpt = content[span.start : span.end]
                chunks.append(
                    DocumentationChunk.model_validate(
                        evidence
                        | {
                            "location_id": location_id,
                            "chunk_id": chunk_id,
                            "continuation": span.continuation,
                            "retrieval_text": f"File: {file.path}\nSection: {heading}\n\n{excerpt}",
                        }
                    )
                )
            processed += 1

        return DocumentationIngestionResult(
            repository_id=repository_id,
            commit_sha=sha,
            configuration=request,
            summary=IngestionSummary(
                discovered_documents=discovered,
                processed_documents=processed,
                skipped_documents=sum(skip_counts.values()),
                sections=len(sections),
                chunks=len(chunks),
                source_bytes_read=source_bytes,
                skip_counts=dict(skip_counts),
                complete=not RESOURCE_SKIPS.intersection(skip_counts),
            ),
            sections=sections,
            chunks=chunks,
            skipped=skipped,
        )
