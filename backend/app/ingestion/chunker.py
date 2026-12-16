from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass

from app.ingestion.markdown_parser import ParsedMarkdown
from app.schemas.documentation import ChunkingConfiguration, ChunkStrategy


@dataclass(frozen=True)
class ChunkSpan:
    start: int
    end: int
    heading_path: tuple[str, ...]
    continuation: bool


def chunk_spans(
    content: str,
    document: ParsedMarkdown,
    strategy: ChunkStrategy,
    config: ChunkingConfiguration,
) -> Iterator[ChunkSpan]:
    if not document.sections:
        return
    if strategy == ChunkStrategy.FIXED_SIZE:
        starts = [section.start for section in document.sections]
        start = 0
        while start < len(content):
            end = min(start + config.target_chars, len(content))
            section = document.sections[bisect_right(starts, start) - 1]
            yield ChunkSpan(start, end, section.heading_path, start > section.start)
            if end == len(content):
                break
            start = end - config.overlap_chars
        return

    for section in document.sections:
        start = section.start
        continuation = False
        while start < section.end:
            target = start + config.target_chars
            hard_end = min(start + config.max_chars, section.end)
            boundary = bisect_right(section.boundaries, target)
            previous = section.boundaries[boundary - 1] if boundary else start
            following = (
                min(section.boundaries[boundary], section.end)
                if boundary < len(section.boundaries)
                else section.end
            )
            split_block = False
            if target >= section.end:
                end = section.end
            elif following <= hard_end and (
                previous <= start or following - target < target - previous
            ):
                end = following
            elif previous > start:
                end = previous
            else:
                line_end = bisect_right(document.line_offsets, hard_end) - 1
                end = document.line_offsets[line_end]
                if end <= start + config.overlap_chars:
                    end = hard_end
                split_block = True
            yield ChunkSpan(start, end, section.heading_path, continuation)
            overlap = min(config.overlap_chars, end - start - 1) if split_block else 0
            start = end - overlap
            continuation = split_block
