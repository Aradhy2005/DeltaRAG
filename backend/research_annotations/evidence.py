from pathlib import Path

from app.ingestion.file_classifier import source_lines, utf8_text
from app.ingestion.repository_service import RepositoryService
from app.schemas.repository import ObjectKind
from research_annotations.schema import Packet

MAX_TREE_ENTRIES = 12_000
MAX_FILES = 32
MAX_BYTES = 64 * 1024


def validate_evidence(packet: Packet, repository: Path) -> None:
    """Check citation existence and range using only pinned, regular Git blobs."""
    refs = {cite.path for ref in packet.references for cite in ref.evidence}
    if len(refs) > MAX_FILES:
        raise ValueError("Annotation evidence exceeds the file budget")

    repository_id = packet.unit.repository_id
    service = RepositoryService({repository_id: repository})
    root = service.open(repository_id)
    sha = service.resolve_revision(root, packet.unit.commit_sha)
    if sha != packet.unit.commit_sha:
        raise ValueError("The annotation revision did not resolve to the declared commit")
    lengths: dict[str, int] = {}
    for index, file in enumerate(service.snapshot_files(root, sha)):
        if index >= MAX_TREE_ENTRIES:
            raise ValueError("Annotation tree discovery exceeded its budget")
        if file.path not in refs:
            continue
        if file.kind != ObjectKind.FILE or file.size_bytes is None or file.size_bytes > MAX_BYTES:
            raise ValueError("A citation did not identify a bounded regular file")
        _, raw = service.blob_bytes(root, file.object_id, file.mode, file.size_bytes)
        text = utf8_text(raw) if raw is not None else None
        if text is None:
            raise ValueError("A citation did not identify supported UTF-8 text")
        lengths[file.path] = len(source_lines(text))
        if len(lengths) == len(refs):
            break
    for ref in packet.references:
        for cite in ref.evidence:
            if cite.path not in lengths or cite.end_line > lengths[cite.path]:
                raise ValueError("A citation points outside the pinned file or line range")
