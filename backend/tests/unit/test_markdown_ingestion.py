from itertools import pairwise

import pytest

from app.ingestion.chunker import ChunkSpan, chunk_spans
from app.ingestion.markdown_parser import (
    MarkdownStructureLimit,
    UnmappedMarkdown,
    parse_markdown,
)
from app.schemas.documentation import ChunkingConfiguration, ChunkStrategy


def test_headings_gaps_and_source_maps() -> None:
    source = (
        "Preamble\r\n\r\n"
        "Developer *Guide*\r\n=================\r\n\r\n"
        "## [Authentication](https://example.invalid)\r\n\r\n"
        "### Token " + "Expiry\r\n\r\n"
        "A paragraph.\r\n\r\n" + "~~~python\r\n# Not a heading\r\n~~~\r\n\r\n"
        "> # A quoted heading\r\n\r\n"
        "## Installation\r\nEnd"
    )
    document = parse_markdown(source)
    assert [section.heading_path for section in document.sections] == [
        (),
        ("Developer Guide",),
        ("Developer Guide", "Authentication"),
        ("Developer Guide", "Authentication", "Token Expiry"),
        ("Developer Guide", "Installation"),
    ]
    assert "".join(source[section.start : section.end] for section in document.sections) == source
    assert document.sections[1].start == document.line_offsets[2]
    assert document.sections[3].start == document.line_offsets[7]
    assert "# Not a heading\r\n" in source[document.sections[3].start : document.sections[3].end]


def test_block_maps_keep_lists_tables_code_and_quotes_whole() -> None:
    blocks = [
        "Leading paragraph with [link](https://example.invalid) and **emphasis**.\n",
        "- first item\n- second item\n",
        "1. ordered item\n2. ordered item\n",
        "| Setting | Value |\n| --- | --- |\n| TOKEN_TTL | 60 |\n",
        "    command --some-option\n    # not an ATX heading\n",
        "> A genuine blockquote\n> with a second line.\n",
        "<script>alert('untrusted')</script>\n",
    ]
    source = "\n".join(blocks)
    parsed = parse_markdown(source)
    [section] = parsed.sections
    assert section.heading_path == ()
    for block in blocks:
        start = source.index(block)
        end = start + len(block)
        assert end in section.boundaries or end + 1 in section.boundaries
        assert not any(start < boundary < end for boundary in section.boundaries)
    config = ChunkingConfiguration(target_chars=128, max_chars=144, overlap_chars=12)
    spans = list(chunk_spans(source, parsed, ChunkStrategy.SECTION_AWARE, config))
    assert all(any(block in source[span.start : span.end] for span in spans) for block in blocks)


@pytest.mark.parametrize("source", ["", " \r\n\t\n"])
def test_empty_markdown(source: str) -> None:
    assert parse_markdown(source).sections == []


def test_source_mapping_and_structure_limits_are_explicit() -> None:
    with pytest.raises(UnmappedMarkdown):
        parse_markdown("title\r======\rtext")
    with pytest.raises(MarkdownStructureLimit):
        parse_markdown("# " + "x" * 257)
    with pytest.raises(MarkdownStructureLimit):
        parse_markdown("# heading\n" * 513)
    with pytest.raises(MarkdownStructureLimit):
        parse_markdown("x\n" * 8193)


@pytest.mark.parametrize("style", [ChunkStrategy.SECTION_AWARE, ChunkStrategy.FIXED_SIZE])
def test_oversized_line_preserves_every_character_and_bounds_overlap(style: ChunkStrategy) -> None:
    source = "hé😊" * 130
    parsed = parse_markdown(source)
    config = ChunkingConfiguration(target_chars=128, max_chars=150, overlap_chars=17)
    spans = list(chunk_spans(source, parsed, style, config))
    assert len(spans) >= 3
    assert spans[0].start == 0 and spans[-1].end == len(source)
    assert all(0 < span.end - span.start <= config.max_chars for span in spans)
    assert all(last.end - following.start == 17 for last, following in pairwise(spans))
    assert spans[0].continuation is False
    assert all(span.continuation for span in spans[1:])
    reconstructed = source[spans[0].start : spans[0].end]
    reconstructed += "".join(
        source[last.end : following.end] for last, following in pairwise(spans)
    )
    assert reconstructed == source


def test_section_aware_code_continuations_and_heading_boundaries() -> None:
    code = "\n".join("    example = 'a value here'" for _ in range(20))
    source = "# First\n\n~~~py\n" + code + "\n~~~\n\n# Second\n\nOther section.\n"
    document = parse_markdown(source)
    config = ChunkingConfiguration(target_chars=128, max_chars=170, overlap_chars=10)
    spans = list(chunk_spans(source, document, ChunkStrategy.SECTION_AWARE, config))
    second_start = source.index("# Second")
    assert spans[-1] == ChunkSpan(second_start, len(source), ("Second",), False)
    assert all(span.end <= second_start for span in spans[:-1])
    assert any(span.continuation for span in spans[:-1])
    assert all(span.end - span.start <= 170 for span in spans)
    assert all(left.end >= right.start for left, right in pairwise(spans))


def test_fixed_size_is_independent_of_heading_boundaries() -> None:
    source = "# A\n" + "x" * 85 + "\n# B\n" + "y" * 90
    config = ChunkingConfiguration(target_chars=128, max_chars=150, overlap_chars=0)
    parsed = parse_markdown(source)
    fixed = list(chunk_spans(source, parsed, ChunkStrategy.FIXED_SIZE, config))
    aware = list(chunk_spans(source, parsed, ChunkStrategy.SECTION_AWARE, config))
    assert fixed[0] == ChunkSpan(0, 128, ("A",), False)
    assert fixed[1].heading_path == ("B",)
    assert aware[0].end == source.index("# B")
    assert aware[1].start == source.index("# B")


def test_section_aware_prefers_a_nearby_block_boundary_under_the_maximum() -> None:
    source = "a" * 100 + "\n\n" + "b" * 100
    config = ChunkingConfiguration(target_chars=128, max_chars=250, overlap_chars=0)
    first, second = chunk_spans(source, parse_markdown(source), ChunkStrategy.SECTION_AWARE, config)
    assert first.end == second.start == 101
