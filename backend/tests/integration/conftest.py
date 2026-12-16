import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "create_demo_repository.py"


def git(root: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            "GIT_AUTHOR_DATE": "2025-01-03T12:00:00+05:30",
            "GIT_COMMITTER_DATE": "2025-01-03T12:00:00+05:30",
        }
    )
    return subprocess.run(
        ["git", "--no-optional-locks", *args],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    ).stdout.strip()


@pytest.fixture
def demo(tmp_path: Path) -> Path:
    destination = tmp_path / "demo"
    subprocess.run(
        [sys.executable, str(SCRIPT), str(destination)],
        check=True,
        capture_output=True,
        timeout=30,
    )
    return destination
