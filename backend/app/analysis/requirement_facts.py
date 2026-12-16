import re
import tomllib
from configparser import ConfigParser, Error
from dataclasses import dataclass, field

from app.schemas.requirements import (
    Category,
    ExtractionDiagnostic,
    FactValue,
    Issue,
    Method,
    RequirementEvidence,
)

MAX_DECLARATIONS = 192
NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,62}[A-Za-z0-9])?"
PY_NAME = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
MODULE = rf"{PY_NAME}(?:\.{PY_NAME}){{0,5}}"
TARGET = re.compile(rf"{MODULE}:{MODULE}", re.ASCII)
ENV_KEY = re.compile(r"(?:export\s+)?([A-Z][A-Z0-9_]{0,63})\s*=", re.ASCII)
VERSION = r"[0-9]{1,10}(?:\.[0-9]{1,10}){0,7}"
SPECIFIER = re.compile(rf"(~=|==|!=|<=|>=|<|>)\s*({VERSION})(\.\*)?", re.ASCII)
DEPENDENCY = re.compile(
    rf"(?P<name>{NAME})(?:\[(?P<extras>{NAME}(?:\s*,\s*{NAME}){{0,7}})\])?\s*(?P<spec>.*)",
    re.ASCII,
)
ALL_CATEGORIES = tuple(Category)
PACKAGING_CATEGORIES = tuple(c for c in Category if c != Category.CONFIGURATION)


def canonical_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def segment(name: str) -> str:
    # A dot cannot alias a scope separator; CLI spelling remains case-sensitive.
    return name.replace(".", "%2E")


def constraint(text: str) -> str | None:
    """Normalize a bounded numeric subset of PEP 440 without importing a runtime dependency."""
    if len(text) > 150:
        return None
    items: set[str] = set()
    for part in text.split(","):
        match = SPECIFIER.fullmatch(part.strip())
        if match is None:
            return None
        operator, version, wildcard = match.groups()
        if wildcard and operator not in {"==", "!="}:
            return None
        if operator == "~=" and "." not in version:
            return None
        normalized = ".".join(str(int(piece)) for piece in version.split("."))
        items.add(operator + normalized + (wildcard or ""))
    return ",".join(sorted(items))


@dataclass(frozen=True)
class Declaration:
    category: Category
    requirement_id: str
    fact_id: str
    value: FactValue
    evidence: RequirementEvidence
    scope_spelling: str = ""


@dataclass
class Extraction:
    repository_id: str
    commit_sha: str
    declarations: list[Declaration] = field(default_factory=list)
    diagnostics: list[ExtractionDiagnostic] = field(default_factory=list)
    files_read: int = 0

    def issue(
        self, issue: Issue, categories: tuple[Category, ...], path: str | None = None
    ) -> None:
        diagnostic = ExtractionDiagnostic(code=issue, categories=sorted(categories), path=path)
        if diagnostic not in self.diagnostics:
            self.diagnostics.append(diagnostic)


@dataclass(frozen=True)
class Source:
    result: Extraction
    path: str
    method: Method

    def issue(self, issue: Issue, *categories: Category) -> None:
        self.result.issue(issue, categories, self.path)

    def record(
        self,
        category: Category,
        requirement_id: str,
        fact_id: str,
        value: FactValue,
        location: tuple[str, ...],
        *,
        lines: tuple[int, int] | None = None,
        scope_spelling: str = "",
    ) -> None:
        if len(self.result.declarations) >= MAX_DECLARATIONS:
            self.result.issue(Issue.FACT_LIMIT, ALL_CATEGORIES)
            return
        self.result.declarations.append(
            Declaration(
                category,
                requirement_id,
                fact_id,
                value,
                RequirementEvidence(
                    repository_id=self.result.repository_id,
                    commit_sha=self.result.commit_sha,
                    path=self.path,
                    location=list(location),
                    start_line=lines[0] if lines else None,
                    end_line=lines[1] if lines else None,
                    method=self.method,
                    support=(
                        "Statically located a top-level function definition"
                        if self.method == Method.PYTHON_AST
                        else "Normalized fields from this declaration"
                    ),
                ),
                scope_spelling,
            )
        )


def identity(source: Source, value: object, location: tuple[str, ...]) -> None:
    if isinstance(value, str) and re.fullmatch(NAME, value):
        source.record(
            Category.PROJECT,
            "project.identity",
            "project.identity",
            FactValue(name=canonical_name(value)),
            location,
        )
    else:
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.PROJECT)


def runtime(source: Source, value: object, location: tuple[str, ...]) -> None:
    normalized = constraint(value) if isinstance(value, str) else None
    if normalized is None:
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.RUNTIME)
        return
    source.record(
        Category.RUNTIME,
        "runtime.python",
        "runtime.python",
        FactValue(name="python", constraint=normalized),
        location,
    )


def dependency(
    source: Source,
    item: object,
    scope: str,
    location: tuple[str, ...],
    *,
    line: int | None = None,
    scope_spelling: str = "",
) -> None:
    match = (
        DEPENDENCY.fullmatch(item.strip()) if isinstance(item, str) and len(item) <= 256 else None
    )
    if match is None:
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.DEPENDENCY)
        return
    raw_name, raw_extras, raw_spec = match.groups()
    spec = constraint(raw_spec) if raw_spec else None
    if raw_spec and spec is None:
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.DEPENDENCY)
        return
    name = canonical_name(raw_name)
    extras = (
        sorted({canonical_name(s.strip()) for s in raw_extras.split(",")}) if raw_extras else []
    )
    req_id = f"dependency.{scope}"
    source.record(
        Category.DEPENDENCY,
        req_id,
        f"{req_id}.{name}",
        FactValue(name=name, scope=scope, constraint=spec, extras=extras),
        location,
        lines=(line, line) if line else None,
        scope_spelling=scope_spelling,
    )


def dependencies(
    source: Source,
    values: object,
    scope: str,
    location: tuple[str, ...],
    spelling: str = "",
) -> None:
    if not isinstance(values, list):
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.DEPENDENCY)
        return
    for index, value in enumerate(values):
        if len(source.result.declarations) >= MAX_DECLARATIONS:
            source.result.issue(Issue.FACT_LIMIT, ALL_CATEGORIES)
            break
        dependency(source, value, scope, (*location, str(index)), scope_spelling=spelling)


def scoped_dependencies(
    source: Source,
    values: object,
    prefix: str,
    location: tuple[str, ...],
) -> None:
    if not isinstance(values, dict):
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.DEPENDENCY)
        return
    normalized: dict[str, str] = {}
    for key, items in values.items():
        if not isinstance(key, str) or not re.fullmatch(NAME, key):
            source.issue(Issue.UNSUPPORTED_DECLARATION, Category.DEPENDENCY)
            continue
        scope = canonical_name(key)
        if scope in normalized and normalized[scope] != key:
            source.issue(Issue.IDENTITY_COLLISION, Category.DEPENDENCY)
        normalized[scope] = key
        dependencies(source, items, f"{prefix}.{scope}", (*location, key), key)


def cli(source: Source, name: object, value: object, location: tuple[str, ...]) -> None:
    if (
        not isinstance(name, str)
        or not re.fullmatch(NAME, name)
        or not isinstance(value, str)
        or len(value) > 180
        or not TARGET.fullmatch(value.strip())
    ):
        source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CLI)
        return
    req_id = "cli." + segment(name)
    source.record(
        Category.CLI,
        req_id,
        req_id,
        FactValue(name=name, target=value.strip()),
        location,
    )


def parse_toml(source: Source, text: str) -> None:
    parsed = tomllib.loads(text)
    project = parsed.get("project")
    if project is not None and not isinstance(project, dict):
        source.issue(Issue.MALFORMED_SOURCE, *PACKAGING_CATEGORIES)
        return
    if isinstance(project, dict):
        dynamic = project.get("dynamic", [])
        dynamic_categories = {
            "name": Category.PROJECT,
            "requires-python": Category.RUNTIME,
            "dependencies": Category.DEPENDENCY,
            "optional-dependencies": Category.DEPENDENCY,
            "scripts": Category.CLI,
            "gui-scripts": Category.CLI,
            "entry-points": Category.CLI,
        }
        if not isinstance(dynamic, list) or any(not isinstance(key, str) for key in dynamic):
            source.issue(Issue.DYNAMIC_DECLARATION, *PACKAGING_CATEGORIES)
        else:
            for field_name, category in dynamic_categories.items():
                if field_name in dynamic:
                    source.issue(Issue.DYNAMIC_DECLARATION, category)
        if "name" in project:
            identity(source, project["name"], ("project", "name"))
        if "requires-python" in project:
            runtime(source, project["requires-python"], ("project", "requires-python"))
        if "dependencies" in project:
            dependencies(source, project["dependencies"], "runtime", ("project", "dependencies"))
        if "optional-dependencies" in project:
            scoped_dependencies(
                source,
                project["optional-dependencies"],
                "optional",
                ("project", "optional-dependencies"),
            )
        scripts = project.get("scripts", {})
        if isinstance(scripts, dict):
            for name, target in scripts.items():
                cli(source, name, target, ("project", "scripts", name))
        else:
            source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CLI)
        if any(project.get(key) for key in ("gui-scripts", "entry-points")):
            source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CLI)

    if "dependency-groups" in parsed:
        scoped_dependencies(
            source, parsed["dependency-groups"], "development", ("dependency-groups",)
        )

    tools = parsed.get("tool", {})
    build = parsed.get("build-system")
    if build is not None:
        packaging = tools.get("uv", {}) if isinstance(tools, dict) else {}
        if isinstance(packaging, dict) and packaging.get("package") is False:
            source.issue(Issue.UNSUPPORTED_DECLARATION, Category.INSTALLATION)
        elif isinstance(build, dict) and isinstance(build.get("requires"), list):
            backend = build.get("build-backend")
            if (
                isinstance(backend, str)
                and len(backend) <= 180
                and re.fullmatch(
                    rf"{MODULE}(?::{MODULE})?",
                    backend,
                )
            ):
                source.record(
                    Category.INSTALLATION,
                    "installation.packaging",
                    "installation.packaging",
                    FactValue(name=backend, scope="build_backend"),
                    ("build-system", "build-backend"),
                )
            else:
                source.issue(Issue.UNSUPPORTED_DECLARATION, Category.INSTALLATION)
            dependencies(source, build["requires"], "build", ("build-system", "requires"))
        else:
            source.issue(Issue.UNSUPPORTED_DECLARATION, Category.INSTALLATION)

    if isinstance(tools, dict) and any(key in tools for key in ("poetry", "flit", "pdm", "hatch")):
        source.issue(Issue.UNSUPPORTED_FORMAT, *PACKAGING_CATEGORIES)


def parse_setup_cfg(source: Source, text: str) -> None:
    config = ConfigParser(interpolation=None, delimiters=("=",), default_section="DEFAULT")
    config.read_string(text)
    if config.defaults():
        source.issue(Issue.UNSUPPORTED_DECLARATION, *PACKAGING_CATEGORIES)
        return
    for section, option, parse in (
        ("metadata", "name", identity),
        ("options", "python_requires", runtime),
    ):
        if config.has_option(section, option):
            parse(source, config.get(section, option), (section, option))
    if config.has_option("options", "install_requires"):
        values = config.get("options", "install_requires").splitlines()
        dependencies(
            source,
            [v.strip() for v in values if v.strip()],
            "runtime",
            ("options", "install_requires"),
        )
    extras = "options.extras_require"
    if config.has_section(extras):
        scoped_dependencies(
            source,
            {
                key: [v.strip() for v in value.splitlines() if v.strip()]
                for key, value in config.items(extras)
            },
            "optional",
            (extras,),
        )
    entries = "options.entry_points"
    if config.has_section(entries):
        for group, value in config.items(entries):
            if group != "console_scripts":
                source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CLI)
                continue
            for index, item in enumerate(v.strip() for v in value.splitlines() if v.strip()):
                name, separator, target = item.partition("=")
                if separator:
                    cli(source, name.strip(), target.strip(), (entries, group, str(index)))
                else:
                    source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CLI)


def parse_lines(source: Source, text: str) -> None:
    for line_no, raw in enumerate(text.splitlines(), 1):
        text_line = raw.strip()
        if not text_line or text_line.startswith("#"):
            continue
        if len(source.result.declarations) >= MAX_DECLARATIONS:
            source.result.issue(Issue.FACT_LIMIT, ALL_CATEGORIES)
            return
        if source.method == Method.ENV_EXAMPLE:
            match = ENV_KEY.match(text_line)
            if match is None:
                source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CONFIGURATION)
                continue
            value = text_line[match.end() :].lstrip()
            # Do not reinterpret a quoted value's continuation as a new variable.
            if value.endswith("\\") or (
                value.startswith(("'", '"')) and value.count(value[0]) != 2
            ):
                source.issue(Issue.UNSUPPORTED_DECLARATION, Category.CONFIGURATION)
                return
            key = match[1]
            req_id = f"configuration.env.{key}"
            source.record(
                Category.CONFIGURATION,
                req_id,
                req_id,
                FactValue(name=key, scope="example_key"),
                (key,),
                lines=(line_no, line_no),
            )
        else:
            dep = re.split(r"\s+#", text_line, maxsplit=1)[0]
            scope = (
                "development.requirements"
                if source.path == "requirements-dev.txt"
                else "requirements"
            )
            dependency(source, dep, scope, ("declaration",), line=line_no)


def parse_metadata(source: Source, raw: bytes) -> None:
    categories = {
        Method.TOML: PACKAGING_CATEGORIES,
        Method.INI: PACKAGING_CATEGORIES,
        Method.REQUIREMENTS: (Category.DEPENDENCY,),
        Method.ENV_EXAMPLE: (Category.CONFIGURATION,),
    }[source.method]
    try:
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("NUL in metadata")
        if source.method == Method.TOML:
            parse_toml(source, text)
        elif source.method == Method.INI:
            parse_setup_cfg(source, text)
        else:
            parse_lines(source, text)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, Error, ValueError, RecursionError):
        # Parser errors can contain raw values. Only return a fixed diagnostic.
        source.issue(Issue.MALFORMED_SOURCE, *categories)
