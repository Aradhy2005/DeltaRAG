import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from app.ingestion.exceptions import RepositoryError
from research_annotations.agreement import compare
from research_annotations.evidence import validate_evidence
from research_annotations.schema import Alignment, Origin, Packet, Record, Unit

MAX_INPUT_BYTES = 2 * 1024 * 1024


def _load[M: Record](kind: type[M], path: Path) -> M:
    with path.open("rb") as stream:
        data = stream.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError("Annotation input exceeds the byte limit")
    return kind.model_validate_json(data)


def _emit(record: Record) -> None:
    data = record.model_dump(mode="json")
    if isinstance(record, Packet):
        references = data["references"]
        for ref in references:
            ref["expected_facts"].sort()
            ref["evidence"].sort(key=lambda e: (e["path"], e["start_line"], e["end_line"]))
        references.sort(key=lambda ref: ref["semantic_key"])
    print(json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage independent, offline annotation packets.")
    commands = parser.add_subparsers(dest="command", required=True)
    template = commands.add_parser("template", help="Write a blank reviewer packet to stdout.")
    template.add_argument("--repository-id", required=True)
    template.add_argument("--commit-sha", required=True)
    template.add_argument("--reviewer-id", required=True)
    template.add_argument("--origin", required=True, choices=list(Origin), type=Origin)
    check = commands.add_parser("validate", help="Validate a packet and its pinned citations.")
    check.add_argument("packet", type=Path)
    check.add_argument("--repository", type=Path, required=True)
    report = commands.add_parser("compare", help="Report agreement using a reviewed alignment.")
    report.add_argument("left", type=Path)
    report.add_argument("right", type=Path)
    report.add_argument("alignment", type=Path)
    report.add_argument("--repository", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "template":
            unit = Unit(
                repository_id=args.repository_id,
                commit_sha=args.commit_sha,
                origin=args.origin,
            )
            _emit(Packet(unit=unit, reviewer_id=args.reviewer_id, complete=False, references=()))
        elif args.command == "validate":
            packet = _load(Packet, args.packet)
            validate_evidence(packet, args.repository)
            _emit(packet)
        else:
            left = _load(Packet, args.left)
            right = _load(Packet, args.right)
            result = compare(left, right, _load(Alignment, args.alignment))
            validate_evidence(left, args.repository)
            validate_evidence(right, args.repository)
            _emit(result)
    except ValidationError as error:
        # Inputs can contain private text. Report only schema error types.
        kinds = sorted({item["type"] for item in error.errors(include_input=False)})
        print("Invalid annotation schema: " + ", ".join(kinds), file=sys.stderr)
        return 2
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, RepositoryError):
        print(
            "Could not read the requested local annotation or pinned Git snapshot.", file=sys.stderr
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
