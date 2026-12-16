import pytest

from app.retrieval.change_query_builder import TEMPLATES, build_query
from app.schemas.changes import FileChange
from app.schemas.deltarag import ChangeQueryConfiguration, ChangeQueryStrategy
from app.schemas.semantic_changes import ChangeCategory, StructuredChange, ValueKind

STRUCTURED = ChangeQueryStrategy.STRUCTURED_DELTA
RAW = ChangeQueryStrategy.UNSTRUCTURED_DELTA


@pytest.fixture
def sample_change() -> StructuredChange:
    return StructuredChange.model_validate(
        {
            "change_id": "source-change",
            "repository_id": "repo",
            "base_sha": "a" * 40,
            "head_sha": "b" * 40,
            "change_type": "CONSTANT_VALUE_CHANGED",
            "symbol_type": "ASSIGNMENT",
            "symbol": "HTTPTimeout_SECONDS",
            "qualified_name": "Config.HTTPTimeout_SECONDS",
            "parent_scope": "Config",
            "property_name": "value",
            "old_value_kind": "LITERAL",
            "new_value_kind": "LITERAL",
            "old_value": 60,
            "new_value": 15,
            "old_fingerprint": "aaa",
            "new_fingerprint": "bbb",
            "old_evidence": None,
            "new_evidence": None,
            "evidence_availability": "NONE",
            "diff_association": "MATCHED",
            "hunks": [
                {
                    "index": 1,
                    "old_start": 1,
                    "old_count": 2,
                    "new_start": 1,
                    "new_count": 2,
                    "old_changed_line_overlap": True,
                    "new_changed_line_overlap": True,
                }
            ],
            "description": "Supplied analyzer description",
        }
    )


@pytest.fixture
def sample_file() -> FileChange:
    return FileChange.model_validate(
        {
            "status": "renamed",
            "old_path": "src/old.py",
            "new_path": "src/new.py",
            "old_mode": "100644",
            "new_mode": "100644",
            "old_object_id": "a",
            "new_object_id": "b",
            "category": "SOURCE_CODE",
            "diff_status": "available",
            "hunks": [
                {
                    "old_start": 1,
                    "old_count": 2,
                    "new_start": 1,
                    "new_count": 2,
                    "lines": [
                        {"kind": "context", "text": "class Config:", "old_line": 1, "new_line": 1},
                        {
                            "kind": "removed",
                            "text": "    HTTPTimeout_SECONDS = 60",
                            "old_line": 2,
                            "new_line": None,
                        },
                        {
                            "kind": "added",
                            "text": "    HTTPTimeout_SECONDS = 15",
                            "old_line": None,
                            "new_line": 2,
                        },
                    ],
                }
            ],
        }
    )


def test_structured_contains_observed_facts_and_reproducible_id(
    sample_change: StructuredChange, sample_file: FileChange
) -> None:
    cfg = ChangeQueryConfiguration()
    query, issue = build_query(sample_change, sample_file, STRUCTURED, cfg)
    assert query is not None and not issue
    assert (
        "Config.HTTPTimeout_SECONDS" in query.text and "config http timeout seconds" in query.text
    )
    assert "from 60 to 15." in query.text
    assert "src/old.py" in query.text and "src/new.py" in query.text
    assert query == build_query(sample_change, sample_file, STRUCTURED, cfg)[0]
    for revised in (
        sample_change.model_copy(update={"change_id": "another-change"}),
        sample_change.model_copy(update={"repository_id": "another"}),
        sample_change.model_copy(update={"head_sha": "c" * 40}),
    ):
        other, _ = build_query(revised, sample_file, STRUCTURED, cfg)
        assert other is not None and query.query_id != other.query_id


def test_raw_uses_both_changed_lines_and_real_file_context(
    sample_change: StructuredChange, sample_file: FileChange
) -> None:
    query, _ = build_query(sample_change, sample_file, RAW, ChangeQueryConfiguration())
    assert query is not None
    assert query.text.splitlines() == [
        "-    HTTPTimeout_SECONDS = 60",
        "+    HTTPTimeout_SECONDS = 15",
        "src/old.py",
        "src/new.py",
        " class Config:",
    ]
    assert (
        build_query(
            sample_change.model_copy(update={"hunks": []}),
            sample_file,
            RAW,
            ChangeQueryConfiguration(),
        )[0]
        is None
    )


@pytest.mark.parametrize("category", [*TEMPLATES])
def test_categories_have_factual_templates(
    category: ChangeCategory, sample_change: StructuredChange, sample_file: FileChange
) -> None:
    change = sample_change.model_copy(update={"change_type": category})
    query, _ = build_query(change, sample_file, STRUCTURED, ChangeQueryConfiguration())
    assert query is not None and TEMPLATES[category] in query.text
    assert "runtime" not in query.text


def test_unsupported_and_nonliteral_changes_and_budget(
    sample_change: StructuredChange, sample_file: FileChange
) -> None:
    config = ChangeQueryConfiguration(max_chars=128, max_model_tokens=20)
    unknown = sample_change.model_copy(
        update={
            "change_type": ChangeCategory.UNCLASSIFIED_STRUCTURAL_CHANGE,
        }
    )
    assert build_query(unknown, sample_file, STRUCTURED, config)[0] is None
    inferred = sample_change.model_copy(
        update={
            "change_type": ChangeCategory.PARAMETER_DEFAULT_CHANGED,
            "property_name": "parameters.timeout.default",
            "old_value_kind": ValueKind.EXPRESSION,
            "new_value_kind": ValueKind.LITERAL,
            "old_value": "Settings().timeout_" * 40,
            "new_value": None,
        }
    )
    result, _ = build_query(
        inferred,
        sample_file,
        STRUCTURED,
        config,
        count_tokens=lambda text: len(text.split()) + 2,
        model_limit=18,
    )
    assert result is not None
    assert len(result.text) <= 128 and result.model_tokens is not None
    assert result.model_token_limit == 18 and result.model_tokens <= 18
    assert "old_property" in result.omitted_fields and "new property (literal): null" in result.text
    assert "parameter" in result.used_fields
    assert (
        build_query(
            inferred,
            sample_file,
            STRUCTURED,
            config,
            count_tokens=lambda text: len(text) + 2,
            model_limit=4,
        )[0]
        is None
    )
