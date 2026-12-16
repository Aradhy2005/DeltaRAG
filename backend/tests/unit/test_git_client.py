import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from app.ingestion.exceptions import GitTimeout, GitUnavailable, RepositoryLimitExceeded
from app.ingestion.git_client import GitClient


@pytest.mark.parametrize(
    ("script", "error"),
    [
        ("import time; time.sleep(2)", GitTimeout),
        ("import sys; sys.stdout.write('x' * 300000)", RepositoryLimitExceeded),
        ("import sys; sys.stderr.write('x' * 300000)", RepositoryLimitExceeded),
    ],
)
def test_command_limits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    script: str,
    error: type[Exception],
) -> None:
    def child(_argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        return subprocess.Popen([sys.executable, "-c", script], **kwargs)

    monkeypatch.setattr("app.ingestion.git_client.Popen", child)
    monkeypatch.setattr("app.ingestion.git_client.shutil.which", lambda _: sys.executable)
    with pytest.raises(error):
        GitClient(timeout=0.5 if error is GitTimeout else 5, output_limit=1024).output(
            tmp_path,
            "rev-parse",
            "--version",
        )


def test_missing_git_and_disallowed_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.ingestion.git_client.shutil.which", lambda _: None)
    with pytest.raises(ValueError, match="not allowed"):
        GitClient().output(tmp_path, "checkout", "HEAD")
    with pytest.raises(GitUnavailable, match="unavailable"):
        GitClient().output(tmp_path, "rev-parse", "HEAD")


@pytest.mark.parametrize(
    ("command", "arguments"),
    [
        ("config", ("core.bare", "true")),
        ("symbolic-ref", ("HEAD", "refs/heads/other")),
        ("cat-file", ("--filters", "HEAD:file")),
    ],
)
def test_disallows_git_write_and_filter_modes(
    tmp_path: Path,
    command: str,
    arguments: tuple[str, ...],
) -> None:
    with pytest.raises(ValueError, match="arguments are not allowed"):
        GitClient().output(tmp_path, command, *arguments)
