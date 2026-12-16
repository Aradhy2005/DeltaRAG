import pytest

from app.changes.diff_parser import parse_patch
from app.ingestion.exceptions import GitOutputError
from app.schemas.changes import LineKind


def test_multiple_hunks_track_lines_and_preserve_source_endings() -> None:
    hunks = parse_patch(
        "diff --git a/example b/example\n"
        "@@ -2,2 +2,2 @@\n context\r\n-old\r\n+new\r\n"
        "@@ -25 +25,2 @@ tail\n-old tail\n\\ No newline at end of file\n"
        "+new tail\n+extra\n\\ No newline at end of file\n"
    )
    assert len(hunks) == 2
    assert [(line.kind, line.old_line, line.new_line, line.text) for line in hunks[0].lines] == [
        (LineKind.CONTEXT, 2, 2, "context\r"),
        (LineKind.REMOVED, 3, None, "old\r"),
        (LineKind.ADDED, None, 3, "new\r"),
    ]
    assert [(line.old_line, line.new_line, line.has_newline) for line in hunks[1].lines] == [
        (25, None, False),
        (None, 25, True),
        (None, 26, False),
    ]


@pytest.mark.parametrize(
    ("patch", "line_numbers"),
    [
        ("@@ -0,0 +1 @@\n+hello\n", (None, 1)),
        ("@@ -1 +0,0 @@\n-goodbye\n", (1, None)),
    ],
)
def test_zero_length_hunk_ranges(patch: str, line_numbers: tuple[int | None, int | None]) -> None:
    line = parse_patch(patch)[0].lines[0]
    assert (line.old_line, line.new_line) == line_numbers


@pytest.mark.parametrize(
    "patch",
    [
        "",
        "Binary files a/file and b/file differ\n",
        "old mode 100644\nnew mode 100755\n",
    ],
)
def test_patches_without_text_hunks(patch: str) -> None:
    assert parse_patch(patch) == []


@pytest.mark.parametrize(
    "patch",
    [
        "@@ -1,2 +1,2 @@\n one\n",
        "@@ -1 +1 @@\n-a\n-b\n",
        "@@ -1 +1 @@\n-a\n+b",
        "@@ -0 +1 @@\n-a\n+b\n",
        "@@ -1 +1 @@\n?bad\n",
        "@@ -1 +1 @@\n-a\n+b\n+extra\n",
        "@@ -1 +1 @@\n-a\n+b\n@@ -1 +2 @@\n-a\n+c\n",
        "@@ -1,2 +1 @@\n-a\n\\ No newline at end of file\n-b\n+c\n",
    ],
)
def test_rejects_incomplete_or_invalid_diff(patch: str) -> None:
    with pytest.raises(GitOutputError):
        parse_patch(patch)
