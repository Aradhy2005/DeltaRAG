from dataclasses import dataclass
from itertools import accumulate

from markdown_it import MarkdownIt
from markdown_it.token import Token

from app.ingestion.file_classifier import source_lines

MAX_HEADING_CHARS = 256
MAX_DOCUMENT_LINES = 8192
MAX_DOCUMENT_SECTIONS = 512


class UnmappedMarkdown(ValueError):
    """Markdown source cannot be mapped to Git's LF-delimited source lines."""


class MarkdownStructureLimit(ValueError):
    """Heading metadata exceeded the supported structural limit."""


@dataclass(frozen=True)
class MarkdownSection:
    start: int
    end: int
    heading_path: tuple[str, ...]
    boundaries: tuple[int, ...]


@dataclass(frozen=True)
class ParsedMarkdown:
    line_offsets: tuple[int, ...]
    sections: list[MarkdownSection]


def _inline_label(token: Token) -> str:
    if token.type in {"text", "code_inline"}:
        return token.content
    if token.type in {"softbreak", "hardbreak"}:
        return " "
    return "".join(_inline_label(child) for child in token.children or ())


def markdown_tokens(content: str) -> list[Token]:
    parser = MarkdownIt("commonmark", {"html": False, "maxNesting": 20}).enable("table")
    return parser.parse(content)


def parse_markdown(content: str) -> ParsedMarkdown:
    if "\r" in content.replace("\r\n", ""):
        raise UnmappedMarkdown("Bare CR is not a Git line boundary")
    line_count = content.count("\n") + bool(content and not content.endswith("\n"))
    if line_count > MAX_DOCUMENT_LINES:
        raise MarkdownStructureLimit("Markdown source exceeds its line limit")

    offsets = tuple(accumulate(map(len, source_lines(content)), initial=0))
    if not content.strip(" \t\r\n"):
        return ParsedMarkdown(offsets, [])

    tokens = markdown_tokens(content)
    sections: list[MarkdownSection] = []
    hierarchy: list[tuple[int, str]] = []
    boundaries: list[int] = []
    section_start = 0
    headings: tuple[str, ...] = ()

    for index, token in enumerate(tokens):
        if token.level != 0 or token.map is None:
            continue
        start_line, end_line = token.map
        if not 0 <= start_line < end_line < len(offsets):
            raise UnmappedMarkdown("Markdown block has an invalid source map")
        start, end = offsets[start_line], offsets[end_line]
        if token.type == "heading_open":
            if start > section_start and content[section_start:start].strip(" \t\r\n"):
                sections.append(MarkdownSection(section_start, start, headings, tuple(boundaries)))
                if len(sections) >= MAX_DOCUMENT_SECTIONS:
                    raise MarkdownStructureLimit("Markdown source exceeds its section limit")
            section_start = start if sections else 0
            boundaries = []
            label = _inline_label(tokens[index + 1]).strip()
            if len(label) > MAX_HEADING_CHARS:
                raise MarkdownStructureLimit("Markdown heading exceeds its label limit")
            level = int(token.tag[1:])
            while hierarchy and hierarchy[-1][0] >= level:
                hierarchy.pop()
            hierarchy.append((level, label))
            headings = tuple(name for _, name in hierarchy)
        if not boundaries or end > boundaries[-1]:
            boundaries.append(end)

    sections.append(MarkdownSection(section_start, len(content), headings, tuple(boundaries)))
    return ParsedMarkdown(offsets, sections)
