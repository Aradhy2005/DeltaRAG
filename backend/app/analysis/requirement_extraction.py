import ast
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from time import monotonic

from app.analysis.requirement_facts import (
    ALL_CATEGORIES,
    PACKAGING_CATEGORIES,
    Extraction,
    Source,
    parse_metadata,
)
from app.analysis.requirement_policy import POLICY_VERSION, evaluate
from app.changes.python_parser import PythonAnalysisError, parse_python
from app.ingestion.exceptions import InvalidSnapshotPath, RepositoryLimitExceeded
from app.ingestion.repository_service import RepositoryService, validate_snapshot_path
from app.schemas.repository import ObjectKind, SnapshotFile
from app.schemas.requirements import (
    Applicability,
    Category,
    ExtractionResult,
    ExtractionSummary,
    FactValue,
    Issue,
    Method,
)

MAX_TREE_ENTRIES = 12_000
MAX_READS = 32
MAX_SOURCE_BYTES = 64 * 1024
MAX_AST_NODES = 5_000
READ_BUDGET_SECONDS = 20.0
METADATA = {
    "pyproject.toml": Method.TOML,
    "setup.cfg": Method.INI,
    "requirements.txt": Method.REQUIREMENTS,
    "requirements-dev.txt": Method.REQUIREMENTS,
    ".env.example": Method.ENV_EXAMPLE,
}
UNSUPPORTED = {
    "setup.py": PACKAGING_CATEGORIES,
    "Pipfile": (Category.RUNTIME, Category.DEPENDENCY),
    "environment.yml": (Category.RUNTIME, Category.DEPENDENCY),
    "environment.yaml": (Category.RUNTIME, Category.DEPENDENCY),
    "requirements.in": (Category.DEPENDENCY,),
    "tox.ini": (Category.RUNTIME,),
    ".env.template": (Category.CONFIGURATION,),
    ".env.sample": (Category.CONFIGURATION,),
}


def _candidates(files: Iterator[SnapshotFile], extraction: Extraction) -> dict[str, SnapshotFile]:
    selected: dict[str, SnapshotFile] = {}
    try:
        for index, file in enumerate(files):
            if index >= MAX_TREE_ENTRIES:
                extraction.issue(Issue.DISCOVERY_LIMIT, ALL_CATEGORIES)
                break
            path = PurePosixPath(file.path)
            if file.path in UNSUPPORTED:
                extraction.issue(Issue.UNSUPPORTED_FORMAT, UNSUPPORTED[file.path], file.path)
            elif file.path not in METADATA and path.name in {"pyproject.toml", "setup.cfg"}:
                # Nested manifests can indicate a separate project. The root-only policy
                # cannot establish repository-wide packaging coverage in that case.
                extraction.issue(Issue.UNSUPPORTED_FORMAT, PACKAGING_CATEGORIES)
            if file.path in METADATA or path.suffix == ".py":
                selected[file.path] = file
    except RepositoryLimitExceeded:
        extraction.issue(Issue.DISCOVERY_LIMIT, ALL_CATEGORIES)
    return selected


class RequirementExtractionService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories

    def extract(self, repository_id: str, revision: str) -> ExtractionResult:
        root = self.repositories.open(repository_id)
        commit = self.repositories.resolve_revision(root, revision)
        return self.extract_pinned(repository_id, root, commit)

    def extract_pinned(self, repository_id: str, root: Path, commit: str) -> ExtractionResult:
        """Extract from an already authorized root and resolved immutable Git commit."""
        extraction = Extraction(repository_id, commit)
        deadline = monotonic() + READ_BUDGET_SECONDS
        files = _candidates(self.repositories.snapshot_files(root, commit), extraction)

        for path, method in sorted(METADATA.items()):
            if path not in files:
                continue
            categories = {
                Method.TOML: PACKAGING_CATEGORIES,
                Method.INI: PACKAGING_CATEGORIES,
                Method.ENV_EXAMPLE: (Category.CONFIGURATION,),
                Method.REQUIREMENTS: (Category.DEPENDENCY,),
            }[method]
            raw = self._read(root, files[path], extraction, deadline, categories)
            if raw is not None:
                parse_metadata(Source(extraction, path, method), raw)
        self._corroborate_cli(root, files, extraction, deadline)

        facts, requirements = evaluate(extraction)
        applicable = sum(req.applicability == Applicability.APPLICABLE for req in requirements)
        not_applicable = sum(
            req.applicability == Applicability.NOT_APPLICABLE for req in requirements
        )
        return ExtractionResult(
            repository_id=repository_id,
            commit_sha=commit,
            policy_version=POLICY_VERSION,
            facts=facts,
            requirements=requirements,
            diagnostics=sorted(
                extraction.diagnostics,
                key=lambda issue: (issue.path or "", issue.code, issue.categories),
            ),
            summary=ExtractionSummary(
                complete=not extraction.diagnostics
                and all(
                    req.applicability != Applicability.UNKNOWN
                    or req.limitations
                    == [
                        Issue.MISSING_EVIDENCE,
                    ]
                    for req in requirements
                ),
                files_read=extraction.files_read,
                fact_count=len(facts),
                applicable=applicable,
                not_applicable=not_applicable,
                unknown=len(requirements) - applicable - not_applicable,
            ),
        )

    def _read(
        self,
        root: Path,
        file: SnapshotFile,
        extraction: Extraction,
        deadline: float,
        categories: tuple[Category, ...],
    ) -> bytes | None:
        if extraction.files_read >= MAX_READS or monotonic() >= deadline:
            extraction.issue(Issue.FILE_LIMIT, categories)
            return None
        try:
            validate_snapshot_path(file.path)
        except InvalidSnapshotPath:
            extraction.issue(Issue.UNSAFE_SOURCE, categories)
            return None
        if file.kind != ObjectKind.FILE or file.size_bytes is None:
            extraction.issue(Issue.UNSAFE_SOURCE, categories, file.path)
            return None
        if file.size_bytes > MAX_SOURCE_BYTES:
            extraction.issue(Issue.FILE_LIMIT, categories, file.path)
            return None
        try:
            _, raw = self.repositories.blob_bytes(root, file.object_id, file.mode, file.size_bytes)
        except RepositoryLimitExceeded:
            extraction.issue(Issue.FILE_LIMIT, categories, file.path)
            return None
        if raw is None:
            extraction.issue(Issue.UNREADABLE_SOURCE, categories, file.path)
            return None
        extraction.files_read += 1
        return raw

    def _corroborate_cli(
        self,
        root: Path,
        files: dict[str, SnapshotFile],
        extraction: Extraction,
        deadline: float,
    ) -> None:
        targets = sorted(
            {
                (item.requirement_id, item.value.target)
                for item in extraction.declarations
                if item.category == Category.CLI and item.value.target is not None
            }
        )
        cached: dict[str, dict[str, list[tuple[int, int]]]] = {}
        for requirement_id, target in targets:
            module, _, symbol = target.partition(":")
            path_stem = module.replace(".", "/")
            possible = [
                path
                for prefix in ("", "src/")
                for suffix in (".py", "/__init__.py")
                if (path := f"{prefix}{path_stem}{suffix}") in files
            ]
            if len(possible) != 1 or "." in symbol:
                extraction.issue(Issue.UNRESOLVED_TARGET, (Category.CLI,))
                continue
            path = possible[0]
            if path not in cached:
                raw = self._read(root, files[path], extraction, deadline, (Category.CLI,))
                cached[path] = self._functions(raw)
            positions = cached[path].get(symbol, [])
            if len(positions) != 1:
                extraction.issue(Issue.UNRESOLVED_TARGET, (Category.CLI,), path)
                continue
            Source(extraction, path, Method.PYTHON_AST).record(
                Category.CLI,
                requirement_id,
                f"{requirement_id}.source",
                FactValue(name=symbol, target=target),
                (symbol,),
                lines=positions[0],
            )

    @staticmethod
    def _functions(raw: bytes | None) -> dict[str, list[tuple[int, int]]]:
        if raw is None:
            return {}
        try:
            source = parse_python(raw, MAX_AST_NODES)
        except PythonAnalysisError:
            return {}
        functions: dict[str, list[tuple[int, int]]] = {}
        for node in source.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.setdefault(node.name, []).append(
                    (node.lineno, node.end_lineno or node.lineno)
                )
        return functions
