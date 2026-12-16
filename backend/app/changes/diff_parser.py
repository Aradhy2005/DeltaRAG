import re

from app.ingestion.exceptions import GitOutputError
from app.schemas.changes import DiffHunk, DiffLine, LineKind

HUNK_HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?")
NO_NEWLINE = r"\ No newline at end of file"
LINE_KINDS = {" ": LineKind.CONTEXT, "+": LineKind.ADDED, "-": LineKind.REMOVED}
PATCH_METADATA = (
    "diff --git ",
    "index ",
    "--- ",
    "+++ ",
    "old mode ",
    "new mode ",
    "new file mode ",
    "deleted file mode ",
    "similarity index ",
    "dissimilarity index ",
    "rename from ",
    "rename to ",
    "Binary files ",
)


def parse_patch(patch: str) -> list[DiffHunk]:
    """Parse one file's patch. A body must exactly satisfy its declared ranges."""
    lines = patch.split("\n")
    if lines.pop():
        raise GitOutputError("Git diff ended without a complete line")
    hunks: list[DiffHunk] = []
    position = 0
    old_end = new_end = 0
    old_ended = new_ended = False

    while position < len(lines):
        header = lines[position]
        if not hunks and header.startswith(PATCH_METADATA):
            position += 1
            continue
        match = HUNK_HEADER.fullmatch(header)
        if match is None:
            raise GitOutputError("Git diff contains an unexpected hunk header")
        old_start, old_count, new_start, new_count = (
            int(match[1]),
            int(match[2] or "1"),
            int(match[3]),
            int(match[4] or "1"),
        )
        if (
            (old_count and not old_start)
            or (new_count and not new_start)
            or not (old_count or new_count)
        ):
            raise GitOutputError("Git diff contains an invalid hunk range")
        old_boundary = old_start if old_count else old_start + 1
        new_boundary = new_start if new_count else new_start + 1
        if old_boundary < old_end or new_boundary < new_end:
            raise GitOutputError("Git diff contains overlapping hunk ranges")
        old_end, new_end = old_boundary + old_count, new_boundary + new_count

        hunk = DiffHunk(
            old_start=old_start,
            old_count=old_count,
            new_start=new_start,
            new_count=new_count,
            lines=[],
        )
        position += 1
        old_used = new_used = 0
        while old_used < old_count or new_used < new_count:
            if position >= len(lines):
                raise GitOutputError("Git diff hunk ended early")
            line = lines[position]
            kind = LINE_KINDS.get(line[:1])
            if kind is None:
                raise GitOutputError("Git diff contains an invalid hunk line")
            has_old = kind != LineKind.ADDED
            has_new = kind != LineKind.REMOVED
            if (has_old and old_ended) or (has_new and new_ended):
                raise GitOutputError("Git diff contains source after the end-of-file marker")
            position += 1
            has_newline = position == len(lines) or lines[position] != NO_NEWLINE
            if not has_newline:
                old_ended = old_ended or has_old
                new_ended = new_ended or has_new
                position += 1
            hunk.lines.append(
                DiffLine(
                    kind=kind,
                    text=line[1:],
                    old_line=old_start + old_used if has_old else None,
                    new_line=new_start + new_used if has_new else None,
                    has_newline=has_newline,
                )
            )
            old_used += has_old
            new_used += has_new
            if old_used > old_count or new_used > new_count:
                raise GitOutputError("Git diff hunk exceeded its declared range")
        hunks.append(hunk)

    return hunks
