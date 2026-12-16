import ast
import codecs
import hashlib
import json
import tokenize
import warnings
from dataclasses import dataclass
from io import BytesIO, StringIO
from threading import Lock

from app.schemas.repository import MAX_FILE_BYTES
from app.schemas.semantic_changes import AnalysisIssueCode, SourceEvidence

MAX_AST_DEPTH = 80
MAX_STATEMENT_TOKENS = 512
MAX_EXCERPT_BYTES = 8192
_PARSE_LOCK = Lock()


def fingerprint(*values: object) -> str:
    canonical = json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def structure(value: object, omitted: frozenset[int] = frozenset()) -> str:
    """Fingerprint AST fields without source positions or separately tracked statements."""

    def fields(item: object) -> object:
        if isinstance(item, ast.AST):
            return (
                type(item).__name__,
                [(name, fields(child)) for name, child in ast.iter_fields(item)],
            )
        if isinstance(item, (list, tuple)):
            return [fields(child) for child in item if id(child) not in omitted]
        if isinstance(item, int) and not isinstance(item, bool):
            return hex(item)
        return repr(item)

    return fingerprint(fields(value))


class PythonAnalysisError(Exception):
    def __init__(self, code: AnalysisIssueCode, line: int | None = None) -> None:
        super().__init__(code.value)
        self.code = code
        self.line = line


@dataclass(frozen=True)
class Position:
    line: int
    byte_column: int


@dataclass(frozen=True)
class Span:
    start: Position
    end: Position


def node_span(node: ast.expr | ast.stmt | ast.arg | ast.alias | ast.keyword) -> Span:
    if node.end_lineno is None or node.end_col_offset is None:
        raise PythonAnalysisError(AnalysisIssueCode.UNMAPPED_SOURCE, node.lineno)
    return Span(
        Position(node.lineno, node.col_offset), Position(node.end_lineno, node.end_col_offset)
    )


@dataclass(frozen=True)
class PythonSource:
    tree: ast.Module
    lines: tuple[bytes, ...]
    bom_bytes: int

    def excerpt(self, span: Span) -> bytes:
        first, last = span.start.line - 1, span.end.line - 1
        start, end = span.start.byte_column, span.end.byte_column
        if not (0 <= first <= last < len(self.lines)):
            raise PythonAnalysisError(AnalysisIssueCode.UNMAPPED_SOURCE)
        if not (0 <= start <= len(self.lines[first]) and 0 <= end <= len(self.lines[last])):
            raise PythonAnalysisError(AnalysisIssueCode.UNMAPPED_SOURCE)
        if first == last:
            return self.lines[first][start:end]
        return b"".join(
            (self.lines[first][start:], *self.lines[first + 1 : last], self.lines[last][:end])
        )

    def whole_span(self) -> Span | None:
        if not self.lines:
            return None
        return Span(Position(1, 0), Position(len(self.lines), len(self.lines[-1])))

    def evidence(self, commit: str, path: str, span: Span | None) -> SourceEvidence | None:
        if span is None:
            return None
        raw = self.excerpt(span)
        return SourceEvidence(
            commit_sha=commit,
            path=path,
            start_line=span.start.line,
            end_line=span.end.line,
            start_byte_column=span.start.byte_column
            + (self.bom_bytes if span.start.line == 1 else 0),
            end_byte_column=span.end.byte_column + (self.bom_bytes if span.end.line == 1 else 0),
            excerpt=raw.decode("utf-8") if len(raw) <= MAX_EXCERPT_BYTES else None,
            content_hash=hashlib.sha256(raw).hexdigest(),
        )


def _check_tokens(text: str) -> None:
    depth = indentation = statement_tokens = 0
    try:
        for token in tokenize.generate_tokens(StringIO(text).readline):
            if token.type == tokenize.INDENT:
                indentation += 1
            elif token.type == tokenize.DEDENT:
                indentation -= 1
            elif token.type == tokenize.NEWLINE:
                statement_tokens = 0
            elif token.type not in {tokenize.NL, tokenize.COMMENT, tokenize.ENDMARKER}:
                statement_tokens += 1
                if token.type == tokenize.OP:
                    if token.string in {"(", "[", "{"}:
                        depth += 1
                    elif token.string in {")", "]", "}"}:
                        depth -= 1
            if depth + indentation > MAX_AST_DEPTH or statement_tokens > MAX_STATEMENT_TOKENS:
                raise PythonAnalysisError(AnalysisIssueCode.AST_LIMIT, token.start[0])
    except tokenize.TokenError as exc:
        line = exc.args[1][0] if len(exc.args) > 1 else None
        raise PythonAnalysisError(AnalysisIssueCode.INVALID_SYNTAX, line) from exc
    except SyntaxError as exc:
        raise PythonAnalysisError(AnalysisIssueCode.INVALID_SYNTAX, exc.lineno) from exc


def parse_python(raw: bytes, max_nodes: int) -> PythonSource:
    if len(raw) > MAX_FILE_BYTES:
        raise PythonAnalysisError(AnalysisIssueCode.FILE_SIZE_LIMIT)
    if b"\0" in raw:
        raise PythonAnalysisError(AnalysisIssueCode.BINARY_SOURCE)
    if b"\r" in raw.replace(b"\r\n", b""):
        raise PythonAnalysisError(AnalysisIssueCode.UNMAPPED_SOURCE)

    try:
        encoding, _ = tokenize.detect_encoding(BytesIO(raw).readline)
        if encoding.lower() not in {"utf-8", "utf8", "utf-8-sig", "ascii", "us-ascii"}:
            raise PythonAnalysisError(AnalysisIssueCode.INVALID_ENCODING)
        text = raw.decode(encoding)
    except (SyntaxError, UnicodeDecodeError) as exc:
        raise PythonAnalysisError(AnalysisIssueCode.INVALID_ENCODING) from exc

    _check_tokens(text)
    try:
        with _PARSE_LOCK, warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                category=SyntaxWarning,
                module=r"^<deltarag-snapshot>$",
            )
            tree = ast.parse(text, filename="<deltarag-snapshot>", feature_version=(3, 12))
    except SyntaxError as exc:
        raise PythonAnalysisError(AnalysisIssueCode.INVALID_SYNTAX, exc.lineno) from exc
    except RecursionError as exc:
        raise PythonAnalysisError(AnalysisIssueCode.AST_LIMIT) from exc

    stack: list[tuple[ast.AST, int]] = [(tree, 1)]
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > max_nodes or depth > MAX_AST_DEPTH:
            raise PythonAnalysisError(AnalysisIssueCode.AST_LIMIT)
        stack.extend((child, depth + 1) for child in ast.iter_child_nodes(node))

    body = raw.removeprefix(codecs.BOM_UTF8)
    parts = body.split(b"\n")
    lines = tuple(part + b"\n" for part in parts[:-1])
    if parts[-1]:
        lines += (parts[-1],)
    return PythonSource(tree, lines, len(raw) - len(body))
