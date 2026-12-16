import re
from collections import defaultdict
from collections.abc import Sequence

from app.schemas.impact import CodeReference, ReferenceKind
from app.schemas.semantic_changes import ChangeCategory, StructuredChange

MAX_PATH_CHARS = 256
IGNORED_CHANGES = {ChangeCategory.DOCSTRING_CHANGED, ChangeCategory.UNCLASSIFIED_STRUCTURAL_CHANGE}
GENERIC_NAMES = {
    "add",
    "args",
    "base",
    "build",
    "call",
    "change",
    "class",
    "clear",
    "close",
    "cls",
    "code",
    "config",
    "count",
    "create",
    "data",
    "default",
    "delete",
    "enabled",
    "execute",
    "field",
    "flag",
    "function",
    "get",
    "handle",
    "helper",
    "index",
    "init",
    "item",
    "kwargs",
    "load",
    "main",
    "make",
    "method",
    "mode",
    "name",
    "open",
    "parse",
    "path",
    "process",
    "read",
    "remove",
    "result",
    "return",
    "run",
    "save",
    "self",
    "set",
    "setup",
    "size",
    "start",
    "state",
    "stop",
    "test",
    "type",
    "update",
    "validate",
    "value",
    "values",
    "write",
}
CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def identifier_parts(text: str) -> tuple[str, ...]:
    return tuple(
        word.casefold()
        for segment in text.split("_")
        for word in CAMEL_BOUNDARY.split(segment)
        if word
    )


def _distinctive(name: str) -> bool:
    return (
        name.isidentifier()
        and len(name.strip("_")) >= 4
        and not (name.startswith("__") and name.endswith("__"))
        and name.casefold() not in GENERIC_NAMES
    )


def reference_paths(change: StructuredChange) -> tuple[tuple[str, str], ...]:
    return tuple(
        dict.fromkeys(
            (side.path, origin)
            for side, origin in (
                (change.old_evidence, "old_path"),
                (change.new_evidence, "new_path"),
            )
            if side is not None
            and 0 < len(side.path) <= MAX_PATH_CHARS
            and not side.path.startswith("/")
            and not any(segment in {"", ".", ".."} for segment in side.path.split("/"))
            and "\\" not in side.path
            and "\n" not in side.path
            and "\r" not in side.path
        )
    )


def extract_references(changes: Sequence[StructuredChange]) -> dict[str, list[CodeReference]]:
    symbol_scopes: defaultdict[str, set[tuple[str, tuple[str, ...]]]] = defaultdict(set)
    qualified_scopes: defaultdict[str, set[tuple[str, ...]]] = defaultdict(set)
    for change in changes:
        paths = tuple(sorted({path for path, _ in reference_paths(change)}))
        symbol_scopes[change.symbol.casefold()].add((change.qualified_name.casefold(), paths))
        qualified_scopes[change.qualified_name.casefold()].add(paths)

    result = {}
    for change in changes:
        references = []
        if change.change_type not in IGNORED_CHANGES:
            name = change.symbol
            qualified = change.qualified_name
            scoped = qualified != name
            if scoped and all(part.isidentifier() for part in qualified.split(".")):
                references.append(
                    CodeReference(
                        kind=ReferenceKind.QUALIFIED_SYMBOL,
                        text=qualified,
                        origin="qualified_name",
                        requires_path_context=len(qualified_scopes[qualified.casefold()]) > 1,
                    )
                )
            for path, origin in reference_paths(change):
                if not any(ref.text == path for ref in references):
                    references.append(
                        CodeReference(kind=ReferenceKind.RELATIVE_PATH, text=path, origin=origin)
                    )
            bare_needs_path = scoped or len(symbol_scopes[name.casefold()]) > 1
            identity_paths = tuple(sorted({path for path, _ in reference_paths(change)}))
            conflicts_in_file = any(
                bool(set(paths).intersection(identity_paths))
                for scope, paths in symbol_scopes[name.casefold()]
                if (scope, paths) != (qualified.casefold(), identity_paths)
            )
            if _distinctive(name) and not conflicts_in_file:
                references.append(
                    CodeReference(
                        kind=ReferenceKind.SYMBOL,
                        text=name,
                        origin="symbol",
                        requires_path_context=bare_needs_path,
                    )
                )
                parts = identifier_parts(name)
                if not bare_needs_path and 2 <= len(parts) <= 8:
                    references.append(
                        CodeReference(
                            kind=ReferenceKind.NORMALIZED_IDENTIFIER,
                            text=" ".join(parts),
                            origin="symbol",
                        )
                    )
            property_parts = change.property_name.split(".")
            if (
                len(property_parts) >= 2
                and property_parts[0] == "parameters"
                and property_parts[1].isidentifier()
            ):
                references.append(
                    CodeReference(
                        kind=ReferenceKind.PARAMETER,
                        text=property_parts[1],
                        origin="property_name",
                    )
                )
        result[change.change_id] = references
    return result
