import ast
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import TypeGuard

from pydantic import JsonValue

from app.changes.python_parser import (
    Position,
    PythonAnalysisError,
    PythonSource,
    Span,
    node_span,
    structure,
)
from app.schemas.semantic_changes import AnalysisIssueCode, ParameterKind, SymbolKind, ValueKind

MAX_VALUE_BYTES = 2048
MAX_IDENTIFIER_BYTES = 256
FUNCTION_KINDS = {
    SymbolKind.FUNCTION,
    SymbolKind.ASYNC_FUNCTION,
    SymbolKind.METHOD,
    SymbolKind.ASYNC_METHOD,
}

type Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
type Binding = ast.Assign | ast.AnnAssign | ast.Import | ast.ImportFrom | Definition


@dataclass(frozen=True)
class Property:
    kind: ValueKind
    value: JsonValue
    fingerprint: str
    span: Span | None
    omitted: bool = False


@dataclass(frozen=True)
class Parameter:
    name: str
    kind: ParameterKind
    span: Span
    annotation: Property | None
    default: Property | None

    def snapshot(self) -> dict[str, JsonValue]:
        result: dict[str, JsonValue] = {"name": self.name, "kind": self.kind}
        for label, value in (("annotation", self.annotation), ("default", self.default)):
            result[label] = (
                {"kind": value.kind, "value": value.value, "fingerprint": value.fingerprint}
                if value is not None
                else {"kind": ValueKind.ABSENT, "value": None}
            )
        return result


@dataclass(frozen=True)
class Symbol:
    name: str
    scope: tuple[str, ...]
    kind: SymbolKind
    span: Span | None
    header: Span | None = None
    properties: dict[str, Property] = field(default_factory=dict)
    parameters: tuple[Parameter, ...] = ()
    import_key: str = ""

    @property
    def path(self) -> tuple[str, ...]:
        return (*self.scope, self.name)

    @property
    def qualified_name(self) -> str:
        return ".".join(self.path)


@dataclass(frozen=True)
class ExtractedPython:
    symbols: list[Symbol]
    module: Symbol
    fingerprint: str


def _snippet(source: PythonSource, span: Span) -> str | None:
    raw = source.excerpt(span)
    return raw.decode("utf-8") if len(raw) <= MAX_VALUE_BYTES else None


def _json_scalar(value: object) -> TypeGuard[str | int | float | None]:
    if isinstance(value, str):
        try:
            return len(value.encode("utf-8")) <= MAX_VALUE_BYTES
        except UnicodeEncodeError:
            return False
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, int):
        return value.bit_length() <= 1024
    return value is None


def _expression(source: PythonSource, expression: ast.expr, *, literal: bool = False) -> Property:
    span = node_span(expression)
    digest = structure(expression)
    if literal and isinstance(expression, ast.Constant):
        value = expression.value
        if _json_scalar(value):
            return Property(ValueKind.LITERAL, value, digest, span)
    if (
        literal
        and isinstance(expression, ast.UnaryOp)
        and isinstance(expression.op, (ast.UAdd, ast.USub))
        and isinstance(expression.operand, ast.Constant)
    ):
        value = expression.operand.value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            signed = -value if isinstance(expression.op, ast.USub) else value
            if _json_scalar(signed):
                return Property(ValueKind.LITERAL, signed, digest, span)
    text = _snippet(source, span)
    return Property(ValueKind.EXPRESSION, text, digest, span, text is None)


def _expression_list(source: PythonSource, nodes: Sequence[ast.expr | ast.keyword]) -> Property:
    digest = structure(nodes)
    if not nodes:
        values: list[JsonValue] = []
        return Property(ValueKind.STRUCTURE, values, digest, None)
    span = Span(node_span(nodes[0]).start, node_span(nodes[-1]).end)
    raw = source.excerpt(span)
    if len(raw) > MAX_VALUE_BYTES:
        return Property(ValueKind.STRUCTURE, None, digest, span, True)
    values = [source.excerpt(node_span(node)).decode("utf-8") for node in nodes]
    return Property(ValueKind.STRUCTURE, values, digest, span)


def _parameters(source: PythonSource, args: ast.arguments) -> tuple[Parameter, ...]:
    positional = args.posonlyargs + args.args
    padding = len(positional) - len(args.defaults)
    defaults: list[ast.expr | None] = [None] * padding + list(args.defaults)
    entries = [
        (parameter, kind, default)
        for parameter, kind, default in zip(
            positional,
            [ParameterKind.POSITIONAL_ONLY] * len(args.posonlyargs)
            + [ParameterKind.POSITIONAL_OR_KEYWORD] * len(args.args),
            defaults,
            strict=True,
        )
    ]
    if args.vararg is not None:
        entries.append((args.vararg, ParameterKind.VAR_POSITIONAL, None))
    entries.extend(
        (parameter, ParameterKind.KEYWORD_ONLY, default)
        for parameter, default in zip(args.kwonlyargs, args.kw_defaults, strict=True)
    )
    if args.kwarg is not None:
        entries.append((args.kwarg, ParameterKind.VAR_KEYWORD, None))
    if any(
        len(parameter.arg.encode("utf-8")) > MAX_IDENTIFIER_BYTES for parameter, _, _ in entries
    ):
        raise PythonAnalysisError(AnalysisIssueCode.SYMBOL_LIMIT)
    return tuple(
        Parameter(
            parameter.arg,
            kind,
            node_span(parameter),
            _expression(source, parameter.annotation) if parameter.annotation is not None else None,
            _expression(source, default, literal=True) if default is not None else None,
        )
        for parameter, kind, default in entries
    )


def _assignment_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    names = [target.id for target in targets if isinstance(target, ast.Name)]
    return names if len(names) == len(targets) else []


def _bindings(
    node: ast.AST,
    scope: tuple[str, ...],
    parent: SymbolKind,
) -> Iterator[tuple[Binding, tuple[str, ...], SymbolKind]]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if isinstance(node, ast.ClassDef):
            kind = SymbolKind.CLASS
        elif isinstance(node, ast.AsyncFunctionDef):
            kind = (
                SymbolKind.ASYNC_METHOD if parent == SymbolKind.CLASS else SymbolKind.ASYNC_FUNCTION
            )
        else:
            kind = SymbolKind.METHOD if parent == SymbolKind.CLASS else SymbolKind.FUNCTION
        yield node, scope, kind
        for statement in node.body:
            yield from _bindings(statement, (*scope, node.name), kind)
        return
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        yield node, scope, SymbolKind.IMPORT
        return
    if (
        isinstance(node, (ast.Assign, ast.AnnAssign))
        and parent in {SymbolKind.MODULE, SymbolKind.CLASS}
        and _assignment_names(node)
    ):
        yield node, scope, SymbolKind.ASSIGNMENT
        return
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, ast.expr):
            yield from _bindings(child, scope, parent)


def _body_properties(
    source: PythonSource,
    body: Sequence[ast.stmt],
    tracked: frozenset[int],
    body_span: Span | None,
) -> dict[str, Property]:
    properties = {}
    statements = body
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        properties["docstring"] = _expression(source, body[0].value, literal=True)
        statements = body[1:]
        body_span = (
            Span(node_span(statements[0]).start, body_span.end)
            if statements and body_span is not None
            else None
        )
    digest = structure(statements, tracked)
    properties["body"] = Property(ValueKind.STRUCTURE, digest, digest, body_span)
    return properties


def _definition(
    source: PythonSource,
    node: Definition,
    scope: tuple[str, ...],
    kind: SymbolKind,
    tracked: frozenset[int],
) -> Symbol:
    statement = node_span(node)
    first_body = node_span(node.body[0]).start
    header = Span(statement.start, first_body)
    span = statement
    if node.decorator_list:
        first_decorator = node_span(node.decorator_list[0]).start
        line = source.lines[first_decorator.line - 1]
        column = line.find(b"@", 0, first_decorator.byte_column)
        span = Span(
            Position(first_decorator.line, column) if column >= 0 else first_decorator,
            statement.end,
        )
    properties = _body_properties(source, node.body, tracked, Span(first_body, statement.end))
    properties["decorators"] = _expression_list(source, node.decorator_list)
    type_parameters = structure(node.type_params)
    properties["type_parameters"] = Property(
        ValueKind.STRUCTURE,
        type_parameters,
        type_parameters,
        header,
    )
    if isinstance(node, ast.ClassDef):
        # Base and keyword lists are separate in the AST but can interleave in source.
        bases: list[ast.expr | ast.keyword] = [*node.bases, *node.keywords]
        bases.sort(key=lambda item: (item.lineno, item.col_offset))
        properties["bases"] = _expression_list(source, bases)
        return Symbol(node.name, scope, kind, span, header, properties)
    if node.returns is not None:
        properties["return_annotation"] = _expression(source, node.returns)
    return Symbol(node.name, scope, kind, span, header, properties, _parameters(source, node.args))


def extract_symbols(source: PythonSource, max_symbols: int) -> ExtractedPython:
    bindings = list(_bindings(source.tree, (), SymbolKind.MODULE))
    tracked = frozenset(id(node) for node, _, _ in bindings)
    symbols: list[Symbol] = []

    for node, scope, kind in bindings:
        first = len(symbols)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                prefix = (
                    "." * node.level + (node.module or "")
                    if isinstance(node, ast.ImportFrom)
                    else None
                )
                name = alias.asname or (
                    alias.name if prefix is not None else alias.name.split(".")[0]
                )
                if len(((prefix or "") + alias.name).encode("utf-8")) > MAX_VALUE_BYTES:
                    raise PythonAnalysisError(AnalysisIssueCode.SYMBOL_LIMIT)
                key = structure((prefix, alias))
                value: dict[str, JsonValue] = {
                    "module": prefix,
                    "name": alias.name,
                    "as": alias.asname,
                }
                span = node_span(node)
                symbols.append(
                    Symbol(
                        name,
                        scope,
                        kind,
                        span,
                        properties={
                            "import": Property(ValueKind.STRUCTURE, value, key, span),
                        },
                        import_key=key,
                    )
                )
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            properties = {}
            if node.value is not None:
                properties["value"] = _expression(source, node.value, literal=True)
            if isinstance(node, ast.AnnAssign):
                properties["annotation"] = _expression(source, node.annotation)
            symbols.extend(
                Symbol(name, scope, kind, node_span(node), properties=properties)
                for name in _assignment_names(node)
            )
        else:
            symbols.append(_definition(source, node, scope, kind, tracked))
        if len(symbols) > max_symbols:
            raise PythonAnalysisError(AnalysisIssueCode.SYMBOL_LIMIT)
        for symbol in symbols[first:]:
            if (
                len(symbol.name.encode("utf-8")) > MAX_IDENTIFIER_BYTES
                or len(symbol.qualified_name.encode("utf-8")) > 1024
            ):
                raise PythonAnalysisError(AnalysisIssueCode.SYMBOL_LIMIT)

    module_span = source.whole_span()
    module = Symbol(
        "<module>",
        (),
        SymbolKind.MODULE,
        module_span,
        properties=_body_properties(source, source.tree.body, tracked, module_span),
    )
    return ExtractedPython(symbols, module, structure(source.tree))
