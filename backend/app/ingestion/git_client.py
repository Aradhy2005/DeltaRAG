import os
import re
import shutil
from collections.abc import Sequence
from pathlib import Path
from subprocess import DEVNULL, PIPE, Popen, TimeoutExpired
from threading import Thread
from typing import BinaryIO

from app.ingestion.exceptions import (
    GitOutputError,
    GitTimeout,
    GitUnavailable,
    RepositoryLimitExceeded,
    RepositoryUnavailable,
)

COMMANDS = frozenset(
    {
        "cat-file",
        "check-ref-format",
        "config",
        "diff",
        "diff-tree",
        "for-each-ref",
        "log",
        "ls-tree",
        "rev-parse",
        "symbolic-ref",
    }
)
OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def object_id(value: str) -> str:
    if not OBJECT_ID.fullmatch(value):
        raise GitOutputError("Git returned an invalid object identifier")
    return value


def decode_git(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GitOutputError("Git metadata or paths are not valid UTF-8") from exc


class GitClient:
    def __init__(self, *, timeout: float = 5, output_limit: int = 4 * 1024 * 1024) -> None:
        if timeout <= 0 or output_limit <= 0:
            raise ValueError("Git limits must be positive")
        self.timeout = timeout
        self.output_limit = output_limit

    def read(
        self,
        repository: Path,
        command: str,
        arguments: Sequence[str],
        *,
        missing_codes: tuple[int, ...] = (),
    ) -> bytes | None:
        if command not in COMMANDS:
            raise ValueError("Git command is not allowed")
        # These Git commands also offer write or filter modes. Admit only the read forms we use.
        if command == "config" and tuple(arguments) != (
            "--file",
            str(repository / ".git" / "config"),
            "--no-includes",
            "--null",
            "--list",
        ):
            raise ValueError("Git config arguments are not allowed")
        if command == "symbolic-ref" and tuple(arguments) != ("--quiet", "HEAD"):
            raise ValueError("Git symbolic-ref arguments are not allowed")
        if command == "cat-file":
            if len(arguments) != 2 or arguments[0] not in {"-s", "blob"}:
                raise ValueError("Git cat-file arguments are not allowed")
            object_id(arguments[1])
        executable = shutil.which("git")
        if executable is None:
            raise GitUnavailable("Git executable is unavailable")
        env = {
            key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")
        }
        env.update(
            {
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_ALLOW_PROTOCOL": "",
                "LC_ALL": "C",
            }
        )
        try:
            process = Popen(
                [
                    str(Path(executable).absolute()),
                    "--no-pager",
                    "-c",
                    "core.fsmonitor=false",
                    "-c",
                    f"core.attributesFile={os.devnull}",
                    "-c",
                    "diff.suppressBlankEmpty=false",
                    command,
                    *arguments,
                ],
                cwd=repository,
                env=env,
                stdin=DEVNULL,
                stdout=PIPE,
                stderr=PIPE,
            )
        except FileNotFoundError as exc:
            raise GitUnavailable("Git executable or repository is unavailable") from exc
        except OSError as exc:
            raise RepositoryUnavailable("Git could not access the configured repository") from exc

        with process:
            assert process.stdout is not None and process.stderr is not None
            buffers: list[bytes] = [b"", b""]
            limits = (self.output_limit, min(self.output_limit, 65536))

            def capture(stream: BinaryIO, index: int) -> None:
                buffers[index] = stream.read(limits[index] + 1)
                if len(buffers[index]) > limits[index]:
                    process.kill()

            readers = [
                Thread(target=capture, args=(process.stdout, 0), daemon=True),
                Thread(target=capture, args=(process.stderr, 1), daemon=True),
            ]
            for reader in readers:
                reader.start()
            try:
                code = process.wait(timeout=self.timeout)
            except TimeoutExpired as exc:
                process.kill()
                process.wait()
                raise GitTimeout("Git operation timed out") from exc
            finally:
                for reader in readers:
                    reader.join()

        if any(len(output) > limit for output, limit in zip(buffers, limits, strict=True)):
            raise RepositoryLimitExceeded("Git output exceeded its configured limit")
        if code in missing_codes:
            return None
        if code:
            raise RepositoryUnavailable("Git could not read the configured repository")
        return buffers[0]

    def output(self, repository: Path, command: str, *arguments: str) -> bytes:
        result = self.read(repository, command, arguments)
        assert result is not None
        return result
