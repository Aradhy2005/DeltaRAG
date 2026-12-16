import codecs

import pytest

from app.changes.python_parser import PythonAnalysisError, parse_python
from app.changes.structural_comparator import SymbolChange, compare_symbols
from app.changes.symbol_extractor import extract_symbols
from app.schemas.semantic_changes import (
    AnalysisIssueCode,
    ParameterKind,
    SymbolKind,
    ValueKind,
)
from app.schemas.semantic_changes import (
    ChangeCategory as Category,
)


def compare(old: str, new: str) -> tuple[list[SymbolChange], tuple[str, ...]]:
    before = extract_symbols(parse_python(old.encode(), 12000), 200)
    after = extract_symbols(parse_python(new.encode(), 12000), 200)
    changes, ambiguous = compare_symbols(before, after)
    return list(changes), ambiguous


def test_literal_annotations_and_dynamic_expressions() -> None:
    changes, ambiguous = compare(
        "TOKEN: int = 60\nVALUE = load(4)\nMIN = -2\nNULL = None\n",
        "TOKEN: float = 15\nVALUE = load(5)\nMIN = -4\nNULL = 'value'\n",
    )
    assert not ambiguous
    token = [change for change in changes if change.symbol.name == "TOKEN"]
    assert {change.category for change in token} == {
        Category.CONSTANT_VALUE_CHANGED,
        Category.ASSIGNMENT_ANNOTATION_CHANGED,
    }
    literal = next(change for change in token if change.category == Category.CONSTANT_VALUE_CHANGED)
    assert literal.old is not None and literal.old.value == 60
    assert literal.new is not None and literal.new.value == 15
    expression = next(change for change in changes if change.symbol.name == "VALUE")
    assert expression.category == Category.ASSIGNMENT_EXPRESSION_CHANGED
    assert expression.old is not None and expression.old.kind == ValueKind.EXPRESSION
    assert expression.new is not None and expression.new.value == "load(5)"
    negative = next(change for change in changes if change.symbol.name == "MIN")
    assert negative.old is not None and negative.old.value == -2
    assert negative.new is not None and negative.new.value == -4
    null = next(change for change in changes if change.symbol.name == "NULL")
    assert null.old is not None and null.old.kind == ValueKind.LITERAL and null.old.value is None


def test_signature_kinds_order_defaults_and_annotations() -> None:
    changes, _ = compare(
        "async def f(first, second, /, mode: int = 1, *args, flag, gone=None, **options) -> int:\n"
        "    return first\n",
        "async def f(second, first, mode: str = 2, *args, flag=None, "
        "added=load(), **options) -> str:\n"
        "    return first\n",
    )
    by_property = {change.property_name: change for change in changes}
    assert {change.category for change in changes} == {
        Category.PARAMETER_ORDER_CHANGED,
        Category.PARAMETER_KIND_CHANGED,
        Category.PARAMETER_DEFAULT_CHANGED,
        Category.PARAMETER_ANNOTATION_CHANGED,
        Category.RETURN_ANNOTATION_CHANGED,
        Category.PARAMETER_REMOVED,
        Category.PARAMETER_ADDED,
    }
    assert all(change.symbol.kind == SymbolKind.ASYNC_FUNCTION for change in changes)
    assert by_property["parameters.first.kind"].old is not None
    assert by_property["parameters.first.kind"].old.value == ParameterKind.POSITIONAL_ONLY
    flag = by_property["parameters.flag.default"]
    assert flag.old is None and flag.new is not None and flag.new.kind == ValueKind.LITERAL
    assert flag.new.value is None
    assert by_property["parameters.gone"].new_span is None
    assert by_property["parameters.added"].old_span is None
    parsed = parse_python(b"def f(a, /, b, *args, c, **kwargs): pass\n", 12000)
    [symbol] = extract_symbols(parsed, 20).symbols
    assert [arg.kind for arg in symbol.parameters] == list(ParameterKind)


def test_nested_scope_and_class_members_have_independent_evidence() -> None:
    before = (
        "class Auth(Base):\n"
        "    @classmethod\n"
        "    def login(cls, retry=1):\n"
        "        def helper():\n"
        "            return 1\n"
        "        return helper()\n"
        "class Admin(Base):\n"
        "    def login(self):\n"
        "        return 3\n"
    )
    after = before.replace("Auth(Base)", "Auth(Other)").replace("@classmethod", "@other")
    after = after.replace("retry=1", "retry=2").replace("return 1", "return 2")
    changes, ambiguous = compare(before, after)
    assert not ambiguous
    assert {(change.symbol.qualified_name, change.category) for change in changes} == {
        ("Auth", Category.CLASS_BASE_CHANGED),
        ("Auth.login", Category.DECORATOR_CHANGED),
        ("Auth.login", Category.PARAMETER_DEFAULT_CHANGED),
        ("Auth.login.helper", Category.FUNCTION_BODY_CHANGED),
    }
    assert (
        next(c for c in changes if c.category == Category.DECORATOR_CHANGED).symbol.kind
        == SymbolKind.METHOD
    )


def test_no_symbol_rename_inferred_and_imports_are_compared_per_alias() -> None:
    changes, _ = compare(
        "import os, sys\nfrom .other import old as binding\n"
        "class Before: pass\n"
        "def foo(): return 1\n",
        "import sys, pathlib\nfrom .other import new as binding\n"
        "class After: pass\n"
        "async def bar(): return 2\n",
    )
    assert {(c.symbol.qualified_name, c.category) for c in changes} == {
        ("os", Category.IMPORT_REMOVED),
        ("pathlib", Category.IMPORT_ADDED),
        ("binding", Category.IMPORT_REMOVED),
        ("binding", Category.IMPORT_ADDED),
        ("Before", Category.CLASS_REMOVED),
        ("After", Category.CLASS_ADDED),
        ("foo", Category.FUNCTION_REMOVED),
        ("bar", Category.FUNCTION_ADDED),
    }


def test_async_conversion_and_untracked_module_body() -> None:
    changes, _ = compare("def f(): pass\nnotify()\n", "async def f(): pass\nnotify('new')\n")
    assert {(c.symbol.name, c.category) for c in changes} == {
        ("f", Category.FUNCTION_KIND_CHANGED),
        ("<module>", Category.UNCLASSIFIED_STRUCTURAL_CHANGE),
    }


def test_added_function_preserves_a_bounded_signature_summary() -> None:
    changes, _ = compare("", "def added(flag=None, *args) -> int: return 0\n")
    [addition] = changes
    assert addition.category == Category.FUNCTION_ADDED and addition.old is None
    assert addition.new is not None and isinstance(addition.new.value, dict)
    assert addition.new.value["return_annotation"] == "int"
    parameters = addition.new.value["parameters"]
    assert isinstance(parameters, list) and isinstance(parameters[0], dict)
    default = parameters[0]["default"]
    assert isinstance(default, dict)
    assert default["kind"] == ValueKind.LITERAL and default["value"] is None


def test_duplicate_symbol_scopes_are_ambiguous() -> None:
    before = "class Auth:\n    def login(self): return 1\nclass Auth: pass\nX=1\n"
    after = "class Auth:\n    def login(self): return 2\nclass Auth: pass\nX=2\n"
    changes, ambiguous = compare(before, after)
    assert ambiguous == ("Auth",)
    assert [(change.symbol.name, change.category) for change in changes] == [
        ("X", Category.CONSTANT_VALUE_CHANGED),
    ]


@pytest.mark.parametrize("leading", ["# unrelated comment\n", "\n\n"])
def test_formatting_comments_and_line_shifts_do_not_create_changes(leading: str) -> None:
    old = "def f(value: int=1):\n    return (value)\n"
    assert compare(old, leading + "def f( value: int = 1 ):\n    return value # note\n") == ([], ())


def test_function_and_class_docstrings_are_separate_from_bodies() -> None:
    old = (
        'class A:\n    """Class docs."""\n'
        '    def f(self):\n        """Function docs."""\n        return 1\n'
    )
    new = old.replace("Class docs", "Updated class docs").replace(
        "Function docs", "Updated function docs"
    )
    changes, _ = compare(old, new)
    assert {(c.symbol.qualified_name, c.category) for c in changes} == {
        ("A", Category.DOCSTRING_CHANGED),
        ("A.f", Category.DOCSTRING_CHANGED),
    }
    simultaneous, _ = compare(old, new.replace("return 1", "return 2"))
    body = next(
        change for change in simultaneous if change.category == Category.FUNCTION_BODY_CHANGED
    )
    assert body.old_span is not None and body.old_span.start.line == 5


def test_unicode_bom_crlf_and_byte_columns() -> None:
    source = parse_python(codecs.BOM_UTF8 + 'name = "é"; côte = "海"\r\n'.encode(), 12000)
    symbols = extract_symbols(source, 10).symbols
    [first, second] = symbols
    before = source.evidence("base", "unicode.py", first.span)
    after = source.evidence("base", "unicode.py", second.span)
    assert before is not None and after is not None
    assert before.start_byte_column == 3 and before.excerpt == 'name = "é"'
    assert after.start_byte_column == len('name = "é"; '.encode()) + 3
    assert after.start_line == after.end_line == 1
    assert after.excerpt == 'côte = "海"'


@pytest.mark.parametrize(
    ("source", "code"),
    [
        (b"def invalid(:\n", AnalysisIssueCode.INVALID_SYNTAX),
        (b"# coding: latin-1\nX = '\xff'\n", AnalysisIssueCode.INVALID_ENCODING),
        (b"X = '\xff'\n", AnalysisIssueCode.INVALID_ENCODING),
        (b"X = '\x00'\n", AnalysisIssueCode.BINARY_SOURCE),
        (b"X = 1\rY = 2\r", AnalysisIssueCode.UNMAPPED_SOURCE),
        (b"X = " + b"(" * 90 + b"1" + b")" * 90, AnalysisIssueCode.AST_LIMIT),
        (b"X = " + b"1+" * 600 + b"1", AnalysisIssueCode.AST_LIMIT),
    ],
)
def test_rejects_unusable_sources(source: bytes, code: AnalysisIssueCode) -> None:
    with pytest.raises(PythonAnalysisError) as problem:
        parse_python(source, 12000)
    assert problem.value.code == code


def test_ast_and_symbol_counts_are_enforced() -> None:
    with pytest.raises(PythonAnalysisError, match="AST_LIMIT"):
        parse_python(b"X = load(1, 2, 3)\n", 3)
    with pytest.raises(PythonAnalysisError, match="SYMBOL_LIMIT"):
        extract_symbols(parse_python(b"X=1\nY=2\n", 12000), 1)


def test_snapshot_syntax_warning_does_not_escape_to_logs(
    recwarn: pytest.WarningsRecorder,
) -> None:
    parse_python(rb"VALUE = '\invalid'", 100)
    assert not recwarn.list
