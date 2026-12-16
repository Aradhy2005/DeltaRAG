import re
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import accumulate

from app.detection.reference_extractor import identifier_parts
from app.ingestion.file_classifier import source_lines
from app.ingestion.markdown_parser import markdown_tokens
from app.schemas.documentation import (
    DocumentationChunk,
    DocumentationIngestionResult,
    DocumentationSection,
)
from app.schemas.impact import (
    CodeReference,
    DocumentationExcerpt,
    MatchContext,
    MatchStrategy,
    ReferenceKind,
)

WORD = re.compile(r"\w+(?:\.\w+)*")
BACKTICKS = re.compile(r"(?<![\\\x60])\x60+")
RANKS = {
    MatchStrategy.QUALIFIED_EXACT: 60,
    MatchStrategy.PATH_EXACT: 50,
    MatchStrategy.IDENTIFIER_EXACT: 40,
    MatchStrategy.QUALIFIED_CASEFOLD: 35,
    MatchStrategy.IDENTIFIER_CASEFOLD: 30,
    MatchStrategy.NORMALIZED_SEQUENCE: 20,
    MatchStrategy.CONTEXTUAL_PARAMETER: 10,
}
CODE_CONTEXTS = frozenset({MatchContext.INLINE_CODE, MatchContext.FENCED_CODE})

type IndexKey = tuple[str, str]


@dataclass(frozen=True)
class Occurrence:
    path: str
    line: int
    start: int
    end: int
    text: str
    context: MatchContext

    def evidence(self, sha: str) -> DocumentationExcerpt:
        return DocumentationExcerpt(
            commit_sha=sha,
            path=self.path,
            start_line=self.line,
            end_line=self.line,
            start_offset=self.start,
            end_offset=self.end,
            text=self.text,
        )


@dataclass(frozen=True)
class DocumentText:
    path: str
    text: str
    lines: list[str]
    offsets: tuple[int, ...]
    chunks: list[DocumentationChunk]
    starts: tuple[int, ...]
    ends: tuple[int, ...]

    def containing_chunks(self, hit: Occurrence) -> list[DocumentationChunk]:
        first = bisect_right(self.ends, hit.start)
        stop = bisect_right(self.starts, hit.start)
        return [chunk for chunk in self.chunks[first:stop] if hit.end <= chunk.end_offset]


@dataclass
class ReferenceIndex:
    documents: dict[str, DocumentText]
    postings: dict[IndexKey, list[Occurrence]] = field(default_factory=dict)
    complete: bool = True


def _documents(result: DocumentationIngestionResult) -> dict[str, DocumentText]:
    sections: defaultdict[str, list[DocumentationSection]] = defaultdict(list)
    for section in result.sections:
        sections[section.path].append(section)
    chunks: defaultdict[str, list[DocumentationChunk]] = defaultdict(list)
    for chunk in result.chunks:
        chunks[chunk.path].append(chunk)
    if chunks.keys() != sections.keys():
        raise ValueError("Documentation sections and chunks do not identify the same files")

    documents = {}
    for path, parts in sorted(sections.items()):
        parts.sort(key=lambda part: part.start_offset)
        end = 0
        for part in parts:
            if (
                part.repository_id != result.repository_id
                or part.commit_sha != result.commit_sha
                or part.start_offset != end
                or part.end_offset - end != len(part.source_content)
            ):
                raise ValueError("Documentation section is outside the pinned source")
            end = part.end_offset
        text = "".join(part.source_content for part in parts)
        ordered = sorted(chunks[path], key=lambda chunk: (chunk.start_offset, chunk.ordinal))
        ends = tuple(chunk.end_offset for chunk in ordered)
        if ends != tuple(sorted(ends)):
            raise ValueError("Documentation chunk bounds do not advance")
        if any(
            chunk.repository_id != result.repository_id
            or chunk.commit_sha != result.commit_sha
            or not 0 <= chunk.start_offset < chunk.end_offset <= len(text)
            or text[chunk.start_offset : chunk.end_offset] != chunk.source_content
            for chunk in ordered
        ):
            raise ValueError("Documentation chunk is outside the pinned source")
        lines = source_lines(text)
        documents[path] = DocumentText(
            path,
            text,
            lines,
            tuple(accumulate(map(len, lines), initial=0)),
            ordered,
            tuple(item.start_offset for item in ordered),
            ends,
        )
    return documents


def reference_key(reference: CodeReference) -> IndexKey:
    if reference.kind == ReferenceKind.RELATIVE_PATH:
        return "path", reference.text
    if reference.kind == ReferenceKind.NORMALIZED_IDENTIFIER:
        return "normalized", reference.text
    return "word", reference.text.casefold()


def match_strategy(reference: CodeReference, hit: Occurrence) -> MatchStrategy:
    if reference.kind == ReferenceKind.RELATIVE_PATH:
        return MatchStrategy.PATH_EXACT
    if reference.kind == ReferenceKind.NORMALIZED_IDENTIFIER:
        return MatchStrategy.NORMALIZED_SEQUENCE
    if reference.kind == ReferenceKind.PARAMETER:
        return MatchStrategy.CONTEXTUAL_PARAMETER
    if reference.kind == ReferenceKind.QUALIFIED_SYMBOL:
        return (
            MatchStrategy.QUALIFIED_EXACT
            if hit.text == reference.text
            else MatchStrategy.QUALIFIED_CASEFOLD
        )
    return (
        MatchStrategy.IDENTIFIER_EXACT
        if hit.text == reference.text
        else MatchStrategy.IDENTIFIER_CASEFOLD
    )


def _inline_spans(line: str) -> list[tuple[int, int]]:
    delimiters = list(BACKTICKS.finditer(line))
    matches: dict[int, int] = {}
    next_run: dict[int, int] = {}
    for index in reversed(range(len(delimiters))):
        size = len(delimiters[index][0])
        if size in next_run:
            matches[index] = next_run[size]
        next_run[size] = index
    spans = []
    index = 0
    while index < len(delimiters):
        end = matches.get(index)
        if end is None:
            index += 1
            continue
        spans.append((delimiters[index].end(), delimiters[end].start()))
        index = end + 1
    return spans


def _valid_word(line: str, match: re.Match[str]) -> bool:
    if not all(part.isidentifier() for part in match[0].split(".")):
        return False
    adjacent = line[max(0, match.start() - 1) : match.start()] + line[match.end() : match.end() + 1]
    return not any(character in "/\\" or ("a" + character).isidentifier() for character in adjacent)


def _normalized_positions(
    line: str,
    words: Sequence[re.Match[str]],
    prefixes: set[tuple[str, ...]],
    wanted: set[tuple[str, ...]],
) -> Iterator[tuple[str, int, int]]:
    parts = [
        identifier_parts(word[0]) if "." not in word[0] and _valid_word(line, word) else ()
        for word in words
    ]
    for index, initial in enumerate(parts):
        if not initial or initial not in prefixes:
            continue
        phrase: tuple[str, ...] = ()
        end = words[index].start()
        for following in range(index, min(index + 8, len(words))):
            word = words[following]
            separator = line[end : word.start()]
            if not parts[following] or (
                following > index and (not separator or separator.strip(" \t"))
            ):
                break
            phrase += parts[following]
            if phrase not in prefixes:
                break
            end = word.end()
            if phrase in wanted:
                yield " ".join(phrase), words[index].start(), end


def _locations(
    line: str,
    word_keys: set[str],
    path_pattern: re.Pattern[str] | None,
    prefixes: set[tuple[str, ...]],
    normalized: set[tuple[str, ...]],
) -> Iterator[tuple[IndexKey, int, int]]:
    if path_pattern is not None:
        for path in path_pattern.finditer(line):
            yield ("path", path[0].removeprefix("./")), path.start(), path.end()
    words = list(WORD.finditer(line))
    for word in words:
        key = word[0].casefold()
        if key in word_keys and _valid_word(line, word):
            yield ("word", key), word.start(), word.end()
    if normalized:
        for phrase, start, end in _normalized_positions(line, words, prefixes, normalized):
            yield ("normalized", phrase), start, end


def build_index(
    result: DocumentationIngestionResult,
    references: Iterable[CodeReference],
    max_postings: int,
) -> ReferenceIndex:
    keys = {reference_key(reference) for reference in references}
    words = {key for kind, key in keys if kind == "word"}
    paths = sorted(
        (key for kind, key in keys if kind == "path"), key=lambda path: (-len(path), path)
    )
    pattern = (
        re.compile(
            r"(?<![\w./\\-])(?:\./)?(?:"
            + "|".join(map(re.escape, paths))
            + r")(?![\w/\\-]|\.[\w./\\-])"
        )
        if paths
        else None
    )
    normalized = {tuple(key.split()) for kind, key in keys if kind == "normalized"}
    prefixes = {parts[:size] for parts in normalized for size in range(1, len(parts) + 1)}
    index = ReferenceIndex(_documents(result))
    if not keys:
        return index
    total = 0
    for path, doc in index.documents.items():
        fenced = {
            line
            for token in markdown_tokens(doc.text)
            if token.type == "fence" and token.map is not None
            for line in range(token.map[0] + 1, token.map[1])
        }
        for number, line in enumerate(doc.lines):
            code_spans = [] if number in fenced else _inline_spans(line)
            for key, start, end in _locations(line, words, pattern, prefixes, normalized):
                if total >= max_postings:
                    index.complete = False
                    return index
                context = MatchContext.FENCED_CODE if number in fenced else MatchContext.PROSE
                previous = bisect_right(code_spans, (start, len(line))) - 1
                if previous >= 0 and end <= code_spans[previous][1]:
                    context = MatchContext.INLINE_CODE
                offset = doc.offsets[number]
                index.postings.setdefault(key, []).append(
                    Occurrence(
                        path,
                        number + 1,
                        offset + start,
                        offset + end,
                        line[start:end],
                        context,
                    )
                )
                total += 1
    return index
