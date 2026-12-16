import json
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from app.changes.python_parser import Span, fingerprint, structure
from app.changes.symbol_extractor import (
    FUNCTION_KINDS,
    MAX_VALUE_BYTES,
    ExtractedPython,
    Property,
    Symbol,
)
from app.schemas.semantic_changes import ChangeCategory as Category
from app.schemas.semantic_changes import SymbolKind, ValueKind


@dataclass(frozen=True)
class SymbolChange:
    category: Category
    symbol: Symbol
    property_name: str
    old: Property | None
    new: Property | None
    old_span: Span | None
    new_span: Span | None


def _changed(old: Property | None, new: Property | None) -> bool:
    return (old.fingerprint if old is not None else None) != (
        new.fingerprint if new is not None else None
    )


def _structured(value: JsonValue, span: Span | None) -> Property:
    return Property(ValueKind.STRUCTURE, value, structure(value), span)


def _symbol_property(symbol: Symbol) -> Property:
    if symbol.kind == SymbolKind.ASSIGNMENT:
        value = symbol.properties.get("value") or symbol.properties.get("annotation")
        if value is not None:
            return value
    if symbol.kind == SymbolKind.IMPORT:
        return symbol.properties["import"]
    digest = fingerprint(
        symbol.kind,
        {name: prop.fingerprint for name, prop in symbol.properties.items()},
        [
            (
                p.name,
                p.kind,
                p.annotation.fingerprint if p.annotation else None,
                p.default.fingerprint if p.default else None,
            )
            for p in symbol.parameters
        ],
    )
    summary: dict[str, JsonValue] = {"kind": symbol.kind}
    if symbol.kind in FUNCTION_KINDS:
        signature: list[JsonValue] = [parameter.snapshot() for parameter in symbol.parameters]
        summary["parameters"] = signature
    for name in ("return_annotation", "decorators", "bases"):
        prop = symbol.properties.get(name)
        if prop is not None:
            summary[name] = prop.value
    omitted = len(json.dumps(summary, ensure_ascii=False).encode("utf-8")) > MAX_VALUE_BYTES
    return Property(
        ValueKind.STRUCTURE,
        {"kind": symbol.kind} if omitted else summary,
        digest,
        symbol.span,
        omitted=omitted,
    )


def _presence(symbol: Symbol, *, added: bool) -> SymbolChange:
    prop = _symbol_property(symbol)
    if symbol.kind == SymbolKind.ASSIGNMENT:
        if symbol.properties.get("value") is not None and prop.kind == ValueKind.LITERAL:
            category = Category.CONSTANT_ADDED if added else Category.CONSTANT_REMOVED
        else:
            category = Category.ASSIGNMENT_ADDED if added else Category.ASSIGNMENT_REMOVED
    elif symbol.kind == SymbolKind.CLASS:
        category = Category.CLASS_ADDED if added else Category.CLASS_REMOVED
    elif symbol.kind == SymbolKind.IMPORT:
        category = Category.IMPORT_ADDED if added else Category.IMPORT_REMOVED
    else:
        category = Category.FUNCTION_ADDED if added else Category.FUNCTION_REMOVED
    return SymbolChange(
        category,
        symbol,
        "binding",
        None if added else prop,
        prop if added else None,
        None if added else symbol.span,
        symbol.span if added else None,
    )


def _property_change(
    old: Symbol,
    new: Symbol,
    name: str,
    category: Category,
    *,
    whole_symbol: bool = False,
) -> SymbolChange | None:
    before, after = old.properties.get(name), new.properties.get(name)
    if not _changed(before, after):
        return None
    old_range = (
        before.span if before is not None and before.span is not None else old.header or old.span
    )
    new_range = (
        after.span if after is not None and after.span is not None else new.header or new.span
    )
    if whole_symbol:
        old_range, new_range = old.span, new.span
    return SymbolChange(category, new, name, before, after, old_range, new_range)


def _signature_changes(old: Symbol, new: Symbol) -> Iterator[SymbolChange]:
    old_parameters = {param.name: param for param in old.parameters}
    new_parameters = {param.name: param for param in new.parameters}
    common = old_parameters.keys() & new_parameters.keys()
    old_order: list[JsonValue] = [name for name in old_parameters if name in common]
    new_order: list[JsonValue] = [name for name in new_parameters if name in common]
    if old_order != new_order:
        yield SymbolChange(
            Category.PARAMETER_ORDER_CHANGED,
            new,
            "parameter_order",
            _structured(old_order, old.header),
            _structured(new_order, new.header),
            old.header,
            new.header,
        )
    for name, removed in old_parameters.items():
        if name not in new_parameters:
            yield SymbolChange(
                Category.PARAMETER_REMOVED,
                new,
                f"parameters.{name}",
                _structured(removed.snapshot(), removed.span),
                None,
                old.header,
                None,
            )
    for name, after in new_parameters.items():
        before = old_parameters.get(name)
        if before is None:
            yield SymbolChange(
                Category.PARAMETER_ADDED,
                new,
                f"parameters.{name}",
                None,
                _structured(after.snapshot(), after.span),
                None,
                new.header,
            )
            continue
        if before.kind != after.kind:
            yield SymbolChange(
                Category.PARAMETER_KIND_CHANGED,
                new,
                f"parameters.{name}.kind",
                _structured(before.kind, old.header),
                _structured(after.kind, new.header),
                old.header,
                new.header,
            )
        for label, old_value, new_value, category in (
            ("default", before.default, after.default, Category.PARAMETER_DEFAULT_CHANGED),
            (
                "annotation",
                before.annotation,
                after.annotation,
                Category.PARAMETER_ANNOTATION_CHANGED,
            ),
        ):
            if _changed(old_value, new_value):
                yield SymbolChange(
                    category,
                    new,
                    f"parameters.{name}.{label}",
                    old_value,
                    new_value,
                    old_value.span if old_value and old_value.span is not None else old.header,
                    new_value.span if new_value and new_value.span is not None else new.header,
                )


def _compare_symbol(old: Symbol, new: Symbol) -> Iterator[SymbolChange]:
    if old.kind != new.kind:
        if old.kind in FUNCTION_KINDS and new.kind in FUNCTION_KINDS:
            yield SymbolChange(
                Category.FUNCTION_KIND_CHANGED,
                new,
                "kind",
                _structured(old.kind, old.header),
                _structured(new.kind, new.header),
                old.header,
                new.header,
            )
        else:
            yield _presence(old, added=False)
            yield _presence(new, added=True)
            return

    properties: tuple[tuple[str, Category], ...]
    if new.kind == SymbolKind.ASSIGNMENT:
        previous, current = old.properties.get("value"), new.properties.get("value")
        category = (
            Category.CONSTANT_VALUE_CHANGED
            if previous
            and current
            and previous.kind == current.kind == ValueKind.LITERAL
            and fingerprint(previous.value) != fingerprint(current.value)
            else Category.ASSIGNMENT_EXPRESSION_CHANGED
        )
        change = _property_change(old, new, "value", category, whole_symbol=True)
        if change is not None:
            yield change
        properties = (("annotation", Category.ASSIGNMENT_ANNOTATION_CHANGED),)
    elif new.kind in FUNCTION_KINDS:
        yield from _signature_changes(old, new)
        properties = (
            ("return_annotation", Category.RETURN_ANNOTATION_CHANGED),
            ("decorators", Category.DECORATOR_CHANGED),
            ("docstring", Category.DOCSTRING_CHANGED),
            ("body", Category.FUNCTION_BODY_CHANGED),
            ("type_parameters", Category.UNCLASSIFIED_STRUCTURAL_CHANGE),
        )
    elif new.kind == SymbolKind.CLASS:
        properties = (
            ("bases", Category.CLASS_BASE_CHANGED),
            ("decorators", Category.DECORATOR_CHANGED),
            ("docstring", Category.DOCSTRING_CHANGED),
            ("body", Category.CLASS_BODY_CHANGED),
            ("type_parameters", Category.UNCLASSIFIED_STRUCTURAL_CHANGE),
        )
    elif new.kind == SymbolKind.MODULE:
        properties = (
            ("docstring", Category.DOCSTRING_CHANGED),
            ("body", Category.UNCLASSIFIED_STRUCTURAL_CHANGE),
        )
    else:
        return
    for field, category in properties:
        change = _property_change(old, new, field, category)
        if change is not None:
            yield change


type SymbolIdentity = tuple[tuple[str, ...], str]


def _groups(symbols: Sequence[Symbol]) -> dict[SymbolIdentity, list[Symbol]]:
    groups: defaultdict[SymbolIdentity, list[Symbol]] = defaultdict(list)
    for symbol in symbols:
        groups[(symbol.path, symbol.import_key)].append(symbol)
    return dict(groups)


def compare_symbols(
    old: ExtractedPython | None,
    new: ExtractedPython | None,
) -> tuple[Iterator[SymbolChange], tuple[str, ...]]:
    if old is not None and new is not None and old.fingerprint == new.fingerprint:
        return iter(()), ()

    old_groups = _groups(old.symbols) if old is not None else {}
    new_groups = _groups(new.symbols) if new is not None else {}
    keys = sorted(old_groups.keys() | new_groups.keys())
    ambiguous = {
        key for key in keys if len(old_groups.get(key, ())) > 1 or len(new_groups.get(key, ())) > 1
    }
    ambiguous_scopes = {path for path, import_key in ambiguous if not import_key}

    def generate() -> Iterator[SymbolChange]:
        emitted = False
        if old is not None and new is not None:
            for change in _compare_symbol(old.module, new.module):
                emitted = True
                yield change
        else:
            module = new.module if new is not None else old.module if old is not None else None
            if module is not None and (doc := module.properties.get("docstring")) is not None:
                emitted = True
                yield SymbolChange(
                    Category.DOCSTRING_CHANGED,
                    module,
                    "docstring",
                    doc if old is not None else None,
                    doc if new is not None else None,
                    doc.span if old is not None else None,
                    doc.span if new is not None else None,
                )
            if module is not None and (body := module.properties["body"]).fingerprint != structure(
                []
            ):
                emitted = True
                yield SymbolChange(
                    Category.UNCLASSIFIED_STRUCTURAL_CHANGE,
                    module,
                    "module_body",
                    body if old is not None else None,
                    body if new is not None else None,
                    body.span if old is not None else None,
                    body.span if new is not None else None,
                )
        for path, import_key in keys:
            if (path, import_key) in ambiguous or any(
                path[:depth] in ambiguous_scopes for depth in range(1, len(path) + 1)
            ):
                continue
            [before] = old_groups.get((path, import_key), [None])
            [after] = new_groups.get((path, import_key), [None])
            if before is None and after is not None:
                emitted = True
                yield _presence(after, added=True)
            elif after is None and before is not None:
                emitted = True
                yield _presence(before, added=False)
            elif before is not None and after is not None:
                for change in _compare_symbol(before, after):
                    emitted = True
                    yield change
        if not emitted and not ambiguous and old is not None and new is not None:
            yield SymbolChange(
                Category.UNCLASSIFIED_STRUCTURAL_CHANGE,
                new.module,
                "module_structure",
                _structured(old.fingerprint, old.module.span),
                _structured(new.fingerprint, new.module.span),
                old.module.span,
                new.module.span,
            )

    return generate(), tuple(sorted({".".join(path) for path, _ in ambiguous}))
