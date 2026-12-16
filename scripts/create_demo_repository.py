"""Create a synthetic DeltaRAG demonstration in a new, designated directory."""

import argparse
import json
import os
import subprocess
from pathlib import Path


def create_demo(destination: Path) -> dict[str, str]:
    destination.mkdir(exist_ok=False)
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )

    def git(*arguments: str) -> str:
        result = subprocess.run(
            ["git", "-c", "core.autocrlf=false", *arguments],
            cwd=destination,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        return result.stdout.strip()

    def write(relative_path: str, text: str) -> None:
        file = destination / relative_path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")

    git("init", "--template=", "--initial-branch=main", "--object-format=sha1")
    git("config", "user.name", "DeltaRAG Synthetic Fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("config", "core.autocrlf", "false")

    write("config/auth.py", "TOKEN_EXPIRY_MINUTES = 60\n")
    write("docs/authentication.md", "Authentication tokens remain valid for one hour.\n")
    write("src/legacy.py", "def legacy():\n    return False\n")
    write(
        "src/old_name.py",
        "def message():\n    return 'before'\n\n# Rename demonstration retains this context.\n",
    )
    write("src/internal.py", "INTERNAL_BUFFER = 16\n")
    write(
        "src/multiple.py",
        "".join(f"VALUE_{index:02} = {index}\n" for index in range(1, 26)),
    )
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "2025-01-01T12:00:00+00:00"
    git("add", "--all")
    git("commit", "--no-gpg-sign", "-m", "Create synthetic base snapshot")
    base = git("rev-parse", "HEAD")
    git("tag", "base")

    write("config/auth.py", "TOKEN_EXPIRY_MINUTES = 15\n")
    (destination / "src" / "legacy.py").unlink()
    (destination / "src" / "old_name.py").rename(destination / "src" / "new_name.py")
    write(
        "src/new_name.py",
        "def message():\n    return 'after'\n\n# Rename demonstration retains this context.\n",
    )
    write("docs/release notes.md", "# Release notes\n\nInitial demonstration notes.\n")
    write("src/internal.py", "INTERNAL_BUFFER = 32\n")
    write(
        "src/multiple.py",
        "".join(
            f"VALUE_{index:02} = {index * 10 if index in {2, 24} else index}\n"
            for index in range(1, 26)
        ),
    )
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "2025-01-02T12:00:00+00:00"
    git("add", "--all")
    git("commit", "--no-gpg-sign", "-m", "Change token expiry and demonstrate Git deltas")
    head = git("rev-parse", "HEAD")
    git("tag", "updated")
    return {"base_sha": base, "head_sha": head}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory under an existing parent")
    args = parser.parse_args()
    try:
        revisions = create_demo(args.destination)
    except FileExistsError:
        parser.exit(2, "Destination already exists. Choose a new directory.\n")
    print(json.dumps(revisions))
