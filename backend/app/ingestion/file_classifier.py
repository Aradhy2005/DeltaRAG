from pathlib import PurePosixPath

from app.schemas.repository import FileCategory

BINARY_EXTENSIONS = {
    ".avif",
    ".dll",
    ".exe",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".mp3",
    ".mp4",
    ".pdf",
    ".png",
    ".pyc",
    ".so",
    ".sqlite",
    ".tar",
    ".webp",
    ".woff2",
    ".zip",
}
DOC_EXTENSIONS = {".adoc", ".markdown", ".md", ".mdx", ".rst"}
CONFIG_EXTENSIONS = {".cfg", ".conf", ".ini", ".json", ".toml", ".xml", ".yaml", ".yml"}
SOURCE_EXTENSIONS = {
    ".c",
    ".cpp",
    ".cs",
    ".go",
    ".h",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".php",
    ".py",
    ".pyi",
    ".rb",
    ".rs",
    ".sh",
    ".sql",
    ".ts",
    ".tsx",
}


def classify_file(path: str, *, binary: bool = False) -> FileCategory:
    file = PurePosixPath(path.lower())
    name, suffix = file.name, file.suffix
    if binary or suffix in BINARY_EXTENSIONS:
        return FileCategory.BINARY
    if suffix in DOC_EXTENSIONS or file.stem in {"readme", "changelog", "contributing", "license"}:
        return FileCategory.DOCUMENTATION
    if suffix in CONFIG_EXTENSIONS or name in {
        ".env",
        ".env.example",
        ".gitignore",
        ".gitattributes",
        "dockerfile",
        "makefile",
    }:
        return FileCategory.CONFIGURATION
    if (
        any(part in {"test", "tests", "__tests__", "spec"} for part in file.parts[:-1])
        or file.stem.startswith("test_")
        or file.stem.endswith(("_test", ".test", ".spec", "_spec"))
        or name == "conftest.py"
    ):
        return FileCategory.TEST
    if suffix in SOURCE_EXTENSIONS:
        return FileCategory.SOURCE_CODE
    return FileCategory.OTHER


def utf8_text(raw: bytes) -> str | None:
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def source_lines(text: str) -> list[str]:
    # Git counts LF-delimited lines and preserves CR as part of CRLF source.
    parts = text.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines
