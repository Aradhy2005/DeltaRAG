import ast
import re
import tomllib
from dataclasses import dataclass
from typing import Literal

from app.changes.python_parser import PythonAnalysisError, parse_python, structure
from app.detection.verification_evidence import (
    SnapshotEvidence,
    credential_text,
    identity,
    sensitive_locator,
)
from app.ingestion.exceptions import InvalidSnapshotPath
from app.ingestion.file_classifier import source_lines
from app.ingestion.repository_service import validate_snapshot_path
from app.schemas.verification import (
    ClaimAssertion,
    ClaimComparison,
    ClaimEvidence,
    ClaimKind,
    ClaimSelector,
    ClaimStatus,
    ClaimTransition,
    ClaimUncertainty,
    RevisionClaimOutcome,
)

MAX_CLAIM_SOURCE_BYTES = 64 * 1024
_SPECIFIER = re.compile(r"(~=|==|!=|<=|>=|<|>)\s*(\d+(?:\.\d+)*(?:\.\*)?)")
_PACKAGE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")
_SCALARS = (str, bool, int, float, type(None))
_PYTHON_KINDS = {ClaimKind.CONSTANT, ClaimKind.SIGNATURE, ClaimKind.SYMBOL_EXISTS}
_TRANSITIONS = {
    (ClaimStatus.SUPPORTED, ClaimStatus.SUPPORTED): ClaimTransition.REMAINS_SUPPORTED,
    (ClaimStatus.SUPPORTED, ClaimStatus.CONTRADICTED): ClaimTransition.NEWLY_CONTRADICTED,
    (ClaimStatus.SUPPORTED, ClaimStatus.UNKNOWN): ClaimTransition.CURRENT_SUPPORT_UNKNOWN,
    (ClaimStatus.CONTRADICTED, ClaimStatus.SUPPORTED): ClaimTransition.CONTRADICTION_RESOLVED,
    (ClaimStatus.CONTRADICTED, ClaimStatus.CONTRADICTED): ClaimTransition.REMAINS_CONTRADICTED,
    (ClaimStatus.CONTRADICTED, ClaimStatus.UNKNOWN): ClaimTransition.CURRENT_CONTRADICTION_UNKNOWN,
    (ClaimStatus.UNKNOWN, ClaimStatus.SUPPORTED): ClaimTransition.SUPPORTED_WITH_UNKNOWN_HISTORY,
    (
        ClaimStatus.UNKNOWN,
        ClaimStatus.CONTRADICTED,
    ): ClaimTransition.CONTRADICTED_WITH_UNKNOWN_HISTORY,
    (ClaimStatus.UNKNOWN, ClaimStatus.UNKNOWN): ClaimTransition.BOTH_UNKNOWN,
}
_REASONS = {
    ClaimUncertainty.MISSING_FILE: "The selected file is absent from this snapshot.",
    ClaimUncertainty.UNAVAILABLE_SOURCE: "The source cannot be inspected as regular UTF-8 text.",
    ClaimUncertainty.SOURCE_LIMIT: "A source inspection limit prevented verification.",
    ClaimUncertainty.INVALID_SOURCE: "The source could not be parsed within verification bounds.",
    ClaimUncertainty.INVALID_LOCATION: "The asserted line does not identify the declaration.",
    ClaimUncertainty.MISSING_DECLARATION: "The selected declaration has no matching source fact.",
    ClaimUncertainty.CONFLICTING_DECLARATIONS: "Ambiguous declarations prevent a decision.",
    ClaimUncertainty.UNSUPPORTED_ASSERTION: "The assertion is outside the static contract.",
    ClaimUncertainty.UNSUPPORTED_DECLARATION: "The declaration has an unsupported static form.",
}


@dataclass(frozen=True)
class Observation:
    observed: Literal["MATCH", "MISMATCH", "ABSENT", "UNDETERMINED"] = "UNDETERMINED"
    uncertainty: ClaimUncertainty | None = None
    lines: tuple[int, int] | None = None


def claim_transition(base: ClaimStatus, target: ClaimStatus) -> ClaimTransition:
    return _TRANSITIONS[base, target]


def _compare(actual: object, expected: object, lines: tuple[int, int]) -> Observation:
    match = type(actual) is type(expected) and actual == expected
    return Observation("MATCH" if match else "MISMATCH", lines=lines)


def _specifiers(value: str) -> tuple[str, ...] | None:
    if not value.strip():
        return ()
    normalized = set()
    for item in value.split(","):
        match = _SPECIFIER.fullmatch(item.strip())
        if match is None:
            return None
        operator, version = match.groups()
        if (version.endswith(".*") and operator not in {"==", "!="}) or (
            operator == "~=" and "." not in version
        ):
            return None
        normalized.add(operator + version)
    return tuple(sorted(normalized))


def _package_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _dependency(project: object, claim: ClaimAssertion, lines: tuple[int, int]) -> Observation:
    expected = _specifiers(claim.expected) if isinstance(claim.expected, str) else None
    if not _PACKAGE.fullmatch(claim.selector) or expected is None:
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION, lines=lines)
    dependencies = project.get("dependencies") if isinstance(project, dict) else None
    if not isinstance(dependencies, list) or any(not isinstance(dep, str) for dep in dependencies):
        return Observation(uncertainty=ClaimUncertainty.MISSING_DECLARATION, lines=lines)
    name = _package_name(claim.selector)
    matches = [
        dep[match.end() :]
        for dep in dependencies
        if (match := _PACKAGE.match(dep)) and _package_name(match[0]) == name
    ]
    if len(matches) != 1:
        reason = (
            ClaimUncertainty.CONFLICTING_DECLARATIONS
            if matches
            else ClaimUncertainty.MISSING_DECLARATION
        )
        return Observation(uncertainty=reason, lines=lines)
    actual = _specifiers(matches[0])
    if actual is None:
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_DECLARATION, lines=lines)
    return _compare(actual, expected, lines)


def _toml(text: str, claim: ClaimAssertion) -> Observation:
    lines = (1, len(source_lines(text)))
    try:
        parsed = tomllib.loads(text.removeprefix("\ufeff"))
    except (tomllib.TOMLDecodeError, RecursionError, ValueError):
        return Observation(uncertainty=ClaimUncertainty.INVALID_SOURCE, lines=lines)
    if claim.kind == ClaimKind.DEPENDENCY:
        return _dependency(parsed.get("project"), claim, lines)
    value: object = parsed
    selector = claim.selector.split(".")
    if claim.kind == ClaimKind.PYTHON_REQUIREMENT and selector != ["project", "requires-python"]:
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION, lines=lines)
    for key in selector:
        if not isinstance(value, dict) or key not in value:
            return Observation(uncertainty=ClaimUncertainty.MISSING_DECLARATION, lines=lines)
        value = value[key]
    if claim.kind == ClaimKind.PYTHON_REQUIREMENT:
        expected = _specifiers(claim.expected) if isinstance(claim.expected, str) else None
        actual = _specifiers(value) if isinstance(value, str) else None
        if not expected:
            return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION, lines=lines)
        if not actual:
            return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_DECLARATION, lines=lines)
        return _compare(actual, expected, lines)
    if not isinstance(value, _SCALARS):
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_DECLARATION, lines=lines)
    return _compare(value, claim.expected, lines)


def _direct_binding(node: ast.stmt, name: str) -> bool:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name == name
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return any(isinstance(target, ast.Name) and target.id == name for target in targets)
    return False


def _ambiguous_binding(node: ast.stmt, name: str) -> bool:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return False
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return any(
            alias.name == "*" or (alias.asname or alias.name.split(".")[0]) == name
            for alias in node.names
        )
    return any(
        isinstance(child, ast.Name)
        and isinstance(child.ctx, (ast.Store, ast.Del))
        and child.id == name
        or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and child.name == name
        or isinstance(child, ast.alias)
        and (child.name == "*" or (child.asname or child.name.split(".")[0]) == name)
        or isinstance(child, (ast.MatchAs, ast.MatchStar, ast.ExceptHandler))
        and child.name == name
        for child in ast.walk(node)
    )


def _header(node: ast.stmt) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return structure(
            (type(node).__name__, node.name, node.args, node.returns, node.type_params)
        )
    if isinstance(node, ast.ClassDef):
        return structure(
            (type(node).__name__, node.name, node.bases, node.keywords, node.type_params)
        )
    return None


def _expected_header(claim: ClaimAssertion) -> str | None:
    if not isinstance(claim.expected, str) or not claim.expected.endswith(":"):
        return None
    try:
        parsed = parse_python((claim.expected + "\n    pass\n").encode(), 2000).tree
    except PythonAnalysisError:
        return None
    if len(parsed.body) != 1:
        return None
    node = parsed.body[0]
    if (
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.name == claim.selector
        and not node.decorator_list
        and len(node.body) == 1
        and isinstance(node.body[0], ast.Pass)
    ):
        return _header(node)
    return None


def _python(text: str, claim: ClaimAssertion, line: int | None) -> Observation:
    whole = (1, len(source_lines(text)))
    if not claim.selector.isidentifier() or (
        claim.kind == ClaimKind.SYMBOL_EXISTS and not isinstance(claim.expected, bool)
    ):
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION, lines=whole)
    expected_header = _expected_header(claim) if claim.kind == ClaimKind.SIGNATURE else None
    if claim.kind == ClaimKind.SIGNATURE and expected_header is None:
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION, lines=whole)
    try:
        tree = parse_python(text.encode(), 12000).tree
    except PythonAnalysisError:
        return Observation(uncertainty=ClaimUncertainty.INVALID_SOURCE, lines=whole)

    declarations = []
    for node in tree.body:
        if _direct_binding(node, claim.selector):
            declarations.append(node)
        elif _ambiguous_binding(node, claim.selector):
            return Observation(uncertainty=ClaimUncertainty.CONFLICTING_DECLARATIONS, lines=whole)
    if len(declarations) > 1:
        return Observation(uncertainty=ClaimUncertainty.CONFLICTING_DECLARATIONS, lines=whole)
    if not declarations:
        if line is not None:
            return Observation(uncertainty=ClaimUncertainty.INVALID_LOCATION, lines=whole)
        if claim.kind == ClaimKind.SYMBOL_EXISTS:
            return Observation("ABSENT", lines=whole)
        return Observation(uncertainty=ClaimUncertainty.MISSING_DECLARATION, lines=whole)

    declaration = declarations[0]
    if line is not None and declaration.lineno != line:
        return Observation(uncertainty=ClaimUncertainty.INVALID_LOCATION, lines=whole)
    end = declaration.end_lineno or declaration.lineno
    if isinstance(declaration, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        end = max(declaration.lineno, declaration.body[0].lineno)
    span = (declaration.lineno, end)
    if claim.kind == ClaimKind.SYMBOL_EXISTS:
        return _compare(True, claim.expected, span)
    if claim.kind == ClaimKind.SIGNATURE:
        actual = _header(declaration)
        if actual is not None:
            return _compare(actual, expected_header, span)
    if isinstance(declaration, (ast.Assign, ast.AnnAssign)) and claim.kind == ClaimKind.CONSTANT:
        value = declaration.value
        if isinstance(value, ast.Constant) and isinstance(value.value, _SCALARS):
            return _compare(value.value, claim.expected, span)
        if (
            isinstance(value, ast.UnaryOp)
            and isinstance(value.op, (ast.UAdd, ast.USub))
            and isinstance(value.operand, ast.Constant)
            and type(value.operand.value) in {int, float}
        ):
            return _compare(ast.literal_eval(value), claim.expected, span)
    return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_DECLARATION, lines=span)


def _inspect(
    reader: SnapshotEvidence, sha: str, path: str, claim: ClaimAssertion, line: int | None
) -> Observation:
    is_python = claim.kind in _PYTHON_KINDS
    expected_extension = ".py" if is_python else ".toml"
    if not path.lower().endswith(expected_extension) or (
        claim.kind in {ClaimKind.PYTHON_REQUIREMENT, ClaimKind.DEPENDENCY}
        and path.rsplit("/", 1)[-1] != "pyproject.toml"
    ):
        return Observation(uncertainty=ClaimUncertainty.UNSUPPORTED_ASSERTION)
    text = reader.read(sha, path)
    entry = reader.trees.get(sha, {}).get(path)
    if entry is None:
        return Observation(uncertainty=ClaimUncertainty.MISSING_FILE)
    if entry.size_bytes is not None and entry.size_bytes > MAX_CLAIM_SOURCE_BYTES:
        return Observation(uncertainty=ClaimUncertainty.SOURCE_LIMIT)
    if not text:
        return Observation(uncertainty=ClaimUncertainty.UNAVAILABLE_SOURCE)
    if not is_python and line is not None:
        return Observation(uncertainty=ClaimUncertainty.INVALID_LOCATION)
    return _python(text, claim, line) if is_python else _toml(text, claim)


def verify_revision(
    reader: SnapshotEvidence,
    sha: str,
    path: str,
    claim: ClaimAssertion,
    *,
    line: int | None = None,
) -> RevisionClaimOutcome:
    """Evaluate the caller's normalized claim against one authorized pinned snapshot."""
    validate_snapshot_path(path)
    if sha not in {reader.base_sha, reader.head_sha}:
        raise ValueError("Claim verification requires a pinned revision")
    if any(
        sensitive_locator(part) or credential_text(part)
        for part in (claim.path, path, claim.selector)
    ):
        raise InvalidSnapshotPath("Credential-bearing locations are outside claim verification.")
    result = _inspect(reader, sha, path, claim, line)
    if result.uncertainty is not None:
        status = ClaimStatus.UNKNOWN
        reasoning = _REASONS[result.uncertainty]
    elif result.observed == "ABSENT":
        status = ClaimStatus.CONTRADICTED if claim.expected else ClaimStatus.SUPPORTED
        reasoning = "The parsed module has no direct top-level declaration of this name."
    else:
        status = ClaimStatus.SUPPORTED if result.observed == "MATCH" else ClaimStatus.CONTRADICTED
        reasoning = (
            "The static declaration matches the assertion."
            if status == ClaimStatus.SUPPORTED
            else "The static declaration differs from the assertion."
        )
    evidence = []
    if result.lines is not None:
        start, end = result.lines
        evidence.append(
            ClaimEvidence(
                evidence_id=identity(reader.repository_id, sha, path, start, end, claim.selector),
                repository_id=reader.repository_id,
                commit_sha=sha,
                path=path,
                start_line=start,
                end_line=end,
                selector=claim.selector,
                observation=result.observed,
            )
        )
    return RevisionClaimOutcome(
        claim_id=identity(reader.repository_id, claim.model_dump(mode="json")),
        claim=ClaimSelector(kind=claim.kind, path=claim.path, selector=claim.selector),
        repository_id=reader.repository_id,
        commit_sha=sha,
        evaluated_path=path,
        status=status,
        evidence=evidence,
        reasoning=reasoning,
        uncertainty=result.uncertainty,
    )


def compare_claim(
    reader: SnapshotEvidence, claim: ClaimAssertion, base_path: str
) -> ClaimComparison:
    before = verify_revision(reader, reader.base_sha, base_path, claim)
    after = verify_revision(reader, reader.head_sha, claim.path, claim, line=claim.target_line)
    return ClaimComparison(
        base=before, target=after, transition=claim_transition(before.status, after.status)
    )
