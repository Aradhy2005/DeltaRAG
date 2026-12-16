"""Create a separate synthetic Git fixture for deterministic baseline scenarios A–G."""

import argparse
import json
import os
import subprocess
from pathlib import Path


def create_baseline_demo(destination: Path) -> dict[str, str]:
    destination.mkdir(exist_ok=False)
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "DeltaRAG B0 Synthetic Fixture",
            "GIT_COMMITTER_NAME": "DeltaRAG B0 Synthetic Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
    )

    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", "-c", "core.autocrlf=false", *args],
            cwd=destination,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        return result.stdout.strip()

    def write(name: str, text: str) -> None:
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    git("init", "--template=", "--initial-branch=main", "--object-format=sha1")
    git("config", "core.autocrlf", "false")
    write("config/auth.py", "TOKEN_EXPIRY_MINUTES = 60\n")
    write(
        "src/features.py",
        (
            "def issue_legacy_session():\n    return 'session'\n\n"
            "def calculate_payload_size(payload):\n    size = len(payload)\n    return size\n"
        ),
    )
    for name, content in (
        ("a-explicit-stale", "TOKEN_EXPIRY_MINUTES defaults to 60."),
        ("b-semantic-only", "Authentication tokens remain valid for one hour."),
        ("c-updated", "TOKEN_EXPIRY_MINUTES defaults to 60."),
        ("d-unrelated", "User profiles support custom avatars."),
        ("e-removed", "Call \x60issue_legacy_session\x60 to open a session."),
        ("f-internal", "Use \x60calculate_payload_size\x60 to get the payload length."),
        ("g-unrelated-number", "Import jobs time out after 60 seconds."),
    ):
        write(f"docs/{name}.md", content + "\n")
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "2025-05-01T12:00:00+00:00"
    git("add", "--all")
    git("commit", "--no-gpg-sign", "-m", "Create synthetic B0 base")
    base = git("rev-parse", "HEAD")
    git("tag", "base")

    write("config/auth.py", "TOKEN_EXPIRY_MINUTES = 15\n")
    write("src/features.py", "def calculate_payload_size(payload):\n    return len(payload)\n")
    write("docs/c-updated.md", "TOKEN_EXPIRY_MINUTES defaults to 15.\n")
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = "2025-05-02T12:00:00+00:00"
    git("add", "--all")
    git("commit", "--no-gpg-sign", "-m", "Apply synthetic B0 source and documentation changes")
    head = git("rev-parse", "HEAD")
    git("tag", "updated")
    return {"base_sha": base, "head_sha": head}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory under an existing parent")
    args = parser.parse_args()
    try:
        revisions = create_baseline_demo(args.destination)
    except FileExistsError:
        parser.exit(2, "Destination already exists. Choose a new directory.\n")
    print(json.dumps(revisions))
