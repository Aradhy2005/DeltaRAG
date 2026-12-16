import json
from collections.abc import Callable, Iterable
from hashlib import sha256
from itertools import islice, zip_longest

from app.detection.reference_extractor import identifier_parts
from app.schemas.changes import DiffLine, FileChange, LineKind
from app.schemas.deltarag import ChangeQueryConfiguration, ChangeQueryStrategy, GeneratedChangeQuery
from app.schemas.semantic_changes import ChangeCategory, SourceEvidence, StructuredChange, ValueKind

BUILDER_VERSION = "1.0.0"
TEMPLATES = {
    ChangeCategory.CONSTANT_ADDED: "Constant assignment added",
    ChangeCategory.CONSTANT_REMOVED: "Constant assignment removed",
    ChangeCategory.CONSTANT_VALUE_CHANGED: "Constant assignment changed",
    ChangeCategory.ASSIGNMENT_ADDED: "Assignment added",
    ChangeCategory.ASSIGNMENT_REMOVED: "Assignment removed",
    ChangeCategory.ASSIGNMENT_EXPRESSION_CHANGED: "Assignment expression changed",
    ChangeCategory.ASSIGNMENT_ANNOTATION_CHANGED: "Assignment annotation changed",
    ChangeCategory.FUNCTION_ADDED: "Function definition added",
    ChangeCategory.FUNCTION_REMOVED: "Function definition removed",
    ChangeCategory.FUNCTION_KIND_CHANGED: "Function definition kind changed",
    ChangeCategory.FUNCTION_BODY_CHANGED: "Function body syntax changed",
    ChangeCategory.PARAMETER_ADDED: "Parameter added",
    ChangeCategory.PARAMETER_REMOVED: "Parameter removed",
    ChangeCategory.PARAMETER_DEFAULT_CHANGED: "Parameter default changed",
    ChangeCategory.PARAMETER_ANNOTATION_CHANGED: "Parameter annotation changed",
    ChangeCategory.PARAMETER_ORDER_CHANGED: "Parameter order changed",
    ChangeCategory.PARAMETER_KIND_CHANGED: "Parameter kind changed",
    ChangeCategory.RETURN_ANNOTATION_CHANGED: "Return annotation changed",
    ChangeCategory.DECORATOR_CHANGED: "Decorator syntax changed",
    ChangeCategory.CLASS_ADDED: "Class definition added",
    ChangeCategory.CLASS_REMOVED: "Class definition removed",
    ChangeCategory.CLASS_BASE_CHANGED: "Class base syntax changed",
    ChangeCategory.CLASS_BODY_CHANGED: "Class body syntax changed",
    ChangeCategory.IMPORT_ADDED: "Import statement added",
    ChangeCategory.IMPORT_REMOVED: "Import statement removed",
    ChangeCategory.DOCSTRING_CHANGED: "Docstring changed",
}
type FieldText = tuple[str, str | None]


def _paths(file: FileChange) -> list[FieldText]:
    if file.old_path == file.new_path and file.new_path is not None:
        return [("path", file.new_path)]
    return [
        (field, path)
        for field, path in (("old_path", file.old_path), ("new_path", file.new_path))
        if path is not None
    ]


def _structured_parts(change: StructuredChange, file: FileChange) -> Iterable[FieldText]:
    yield "qualified_name", change.qualified_name
    yield "category", TEMPLATES[change.change_type] + "."
    if change.change_type == ChangeCategory.CONSTANT_VALUE_CHANGED:
        literal = f"from {json.dumps(change.old_value)} to {json.dumps(change.new_value)}."
        yield "literal_transition", literal
    else:
        for field, kind, value, fingerprint in (
            ("old_property", change.old_value_kind, change.old_value, change.old_fingerprint),
            ("new_property", change.new_value_kind, change.new_value, change.new_fingerprint),
        ):
            if kind != ValueKind.ABSENT:
                if value is None and kind != ValueKind.LITERAL:
                    yield field, None
                    continue
                if change.property_name == "body" and value == fingerprint:
                    continue  # Fingerprints identify observed syntax but are not retrieval text.
                rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
                yield (
                    field,
                    f"{field.replace('_', ' ')} ({kind.value.lower()}): {rendered}",
                )
    if change.property_name.startswith("parameters."):
        yield "parameter", change.property_name.split(".", 2)[1]
    words = " ".join(
        part for name in change.qualified_name.split(".") for part in identifier_parts(name)
    )
    if words and words != change.qualified_name:
        yield "normalized_identifier", words
    yield from _paths(file)
    yield "symbol_type", change.symbol_type.value.lower().replace("_", " ")
    yield "property_name", change.property_name
    for field, evidence in (
        ("old_excerpt", change.old_evidence),
        ("new_excerpt", change.new_evidence),
    ):
        if evidence is not None:
            yield field, evidence.excerpt


def _within(line: int | None, evidence: SourceEvidence | None) -> bool:
    return (
        line is not None
        and evidence is not None
        and evidence.start_line <= line <= evidence.end_line
    )


def _raw_parts(change: StructuredChange, file: FileChange) -> Iterable[FieldText]:
    # Give both sides the opportunity to contribute before adding neighboring context.
    removed: list[tuple[bool, int, int, DiffLine]] = []
    added: list[tuple[bool, int, int, DiffLine]] = []
    context: list[tuple[int, int, DiffLine]] = []
    for ref in change.hunks:
        for index, line in enumerate(file.hunks[ref.index - 1].lines, 1):
            if line.kind == LineKind.REMOVED:
                removed.append(
                    (not _within(line.old_line, change.old_evidence), ref.index, index, line)
                )
            elif line.kind == LineKind.ADDED:
                added.append(
                    (not _within(line.new_line, change.new_evidence), ref.index, index, line)
                )
            else:
                context.append((ref.index, index, line))

    def order(item: tuple[bool, int, int, DiffLine]) -> tuple[bool, int, int]:
        return item[:3]

    for pair, (old, new) in enumerate(
        zip_longest(sorted(removed, key=order), sorted(added, key=order))
    ):
        for field, mark, item in (("removed", "-", old), ("added", "+", new)):
            if item is not None:
                _, hunk, index, line = item
                yield f"hunk_{hunk}_{field}_{index}", mark + line.text.rstrip("\r\n")
        if pair == 0:
            yield from _paths(file)
    for hunk, index, line in context:
        yield f"hunk_{hunk}_context_{index}", " " + line.text.rstrip("\r\n")


def build_query(
    change: StructuredChange,
    file: FileChange | None,
    strategy: ChangeQueryStrategy,
    config: ChangeQueryConfiguration,
    *,
    count_tokens: Callable[[str], int] | None = None,
    model_limit: int | None = None,
) -> tuple[GeneratedChangeQuery | None, str]:
    if change.change_type not in TEMPLATES or file is None:
        return None, "No classified source change with verified file correspondence."
    if strategy == ChangeQueryStrategy.UNSTRUCTURED_DELTA and not change.hunks:
        return None, "No overlapping raw Git hunk for this change."
    limit = min(config.max_model_tokens, model_limit) if model_limit is not None else None
    if (count_tokens is None) != (limit is None):
        raise ValueError("Tokenizer and model limit must be provided together")

    parts = (
        _structured_parts(change, file)
        if strategy == ChangeQueryStrategy.STRUCTURED_DELTA
        else _raw_parts(change, file)
    )
    used: list[str] = []
    omitted: list[str] = []
    text = ""
    token_count = None
    if strategy == ChangeQueryStrategy.UNSTRUCTURED_DELTA:
        parts = islice(parts, config.max_raw_fields + 1)
    for index, (field, value) in enumerate(parts):
        if strategy == ChangeQueryStrategy.UNSTRUCTURED_DELTA and index == config.max_raw_fields:
            omitted.append("remaining_raw_fields")
            break
        if value is None:
            omitted.append(field)
            continue
        value = value.strip("\r\n")
        if not value.strip():
            continue
        trial = f"{text}\n{value}" if text else value
        if len(trial) > config.max_chars:
            omitted.append(field)
            continue
        tokens = count_tokens(trial) if count_tokens is not None else None
        if tokens is not None and limit is not None and tokens > limit:
            omitted.append(field)
            continue
        used.append(field)
        text, token_count = trial, tokens
    if strategy == ChangeQueryStrategy.UNSTRUCTURED_DELTA:
        usable = any("_added_" in field or "_removed_" in field for field in used)
    else:
        usable = "qualified_name" in used and "category" in used
    if not usable:
        return None, "Required query evidence did not fit the configured budget."

    identity = [
        BUILDER_VERSION,
        strategy,
        change.repository_id,
        change.base_sha,
        change.head_sha,
        change.change_id,
        config.model_dump(),
        limit,
        used,
        omitted,
        text,
    ]
    query_id = sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return GeneratedChangeQuery(
        query_id=query_id,
        strategy=strategy,
        change_id=change.change_id,
        repository_id=change.repository_id,
        base_sha=change.base_sha,
        head_sha=change.head_sha,
        text=text,
        used_fields=used,
        omitted_fields=omitted,
        configuration=config,
        model_token_limit=limit,
        model_tokens=token_count,
    ), ""
