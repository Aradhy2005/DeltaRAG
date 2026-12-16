import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import SCRIPT, git
from fastapi.testclient import TestClient

from app.changes.change_service import ChangeService
from app.core.config import Settings
from app.ingestion.exceptions import (
    InvalidRevision,
    InvalidSnapshotPath,
    RepositoryLimitExceeded,
    RepositoryUnavailable,
    RevisionNotFound,
    SnapshotFileNotFound,
    UnknownRepository,
)
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.schemas.changes import ChangeStatus, DiffStatus, LineKind
from app.schemas.repository import MAX_FILE_BYTES, ContentStatus, FileCategory, ObjectKind


@pytest.fixture
def service(demo: Path) -> RepositoryService:
    return RepositoryService({"demo": demo})


def test_repository_info_history_and_authorization(
    demo: Path,
    service: RepositoryService,
    tmp_path: Path,
) -> None:
    info = service.information("demo")
    assert info.branch == "main"
    assert info.head_sha == git(demo, "rev-parse", "updated")
    assert info.has_history and not info.detached
    commits = service.history("demo", "HEAD", 2)
    assert commits.commit_sha == info.head_sha
    assert commits.commits[0].parents == [commits.commits[1].sha]
    assert commits.commits[1].parents == []
    assert commits.commits[0].short_sha == commits.commits[0].sha[:12]
    assert commits.commits[0].timestamp.utcoffset() is not None
    assert commits.commits[0].subject.startswith("Change token expiry")
    assert len(service.history("demo", "HEAD", 1).commits) == 1
    with pytest.raises(UnknownRepository):
        service.information(str(demo))
    with pytest.raises(RepositoryUnavailable):
        RepositoryService({"invalid": tmp_path}).information("invalid")
    with pytest.raises(RepositoryUnavailable):
        RepositoryService({"missing": tmp_path / "missing"}).information("missing")

    git(demo, "checkout", "--detach", "base")
    detached = service.information("demo")
    assert detached.detached and detached.branch is None
    assert detached.head_sha == commits.commits[1].sha


def test_empty_repository(tmp_path: Path) -> None:
    git(tmp_path, "init", "--template=", "--initial-branch=main")
    service = RepositoryService({"empty": tmp_path})
    info = service.information("empty")
    assert info.branch == "main" and info.head_sha is None and not info.has_history
    assert not info.detached and not service.history("empty", "HEAD", 10).commits
    with pytest.raises(RevisionNotFound):
        service.files("empty", "HEAD", 0, 20)


def test_rejects_metadata_indirection_and_config_includes(
    demo: Path,
    tmp_path: Path,
    service: RepositoryService,
) -> None:
    linked = tmp_path / "linked"
    linked.mkdir()
    (linked / ".git").write_text(f"gitdir: {demo / '.git'}", encoding="utf-8")
    with pytest.raises(RepositoryUnavailable):
        RepositoryService({"linked": linked}).information("linked")
    external = tmp_path / "outside.cfg"
    external.write_text("[core]\n\tbare = true\n", encoding="utf-8")
    git(demo, "config", "include.path", str(external))
    with pytest.raises(RepositoryUnavailable, match="unsupported Git configuration"):
        service.information("demo")
    config = demo / ".git" / "config"
    config.write_text("[core]\n\trepositoryformatversion = 0\n", encoding="utf-8")
    (demo / ".git" / "objects" / "info" / "alternates").write_text(
        str(linked),
        encoding="utf-8",
    )
    with pytest.raises(RepositoryUnavailable, match="indirection"):
        service.information("demo")


def test_inherited_git_environment_cannot_redirect_access(
    demo: Path,
    service: RepositoryService,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = git(demo, "rev-parse", "HEAD")
    for variable in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_WORK_TREE"):
        monkeypatch.setenv(variable, str(tmp_path / "outside"))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.bare")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")
    assert service.information("demo").head_sha == expected


def test_repository_diff_helpers_are_disabled(demo: Path, service: RepositoryService) -> None:
    git(demo, "config", "diff.external", "missing-deltarag-diff-helper")
    git(demo, "config", "diff.custom.textconv", "missing-deltarag-textconv-helper")
    (demo / ".gitattributes").write_text("*.py diff=custom\n", encoding="utf-8")
    assert ChangeService(service).compare("demo", "base", "updated").summary.files_changed == 6


def test_revision_resolution_and_ambiguity(demo: Path, service: RepositoryService) -> None:
    root = service.open("demo")
    head = git(demo, "rev-parse", "updated")
    assert service.resolve_revision(root, "HEAD") == head
    assert service.resolve_revision(root, head[:14]) == head
    assert service.resolve_revision(root, "refs/heads/main") == head
    git(demo, "tag", "-am", "Annotated tag", "annotated", "updated")
    assert service.resolve_revision(root, "annotated") == head

    git(demo, "branch", "updated", "base")
    with pytest.raises(InvalidRevision, match="ambiguous"):
        service.resolve_revision(root, "updated")
    assert service.resolve_revision(root, "refs/tags/updated") == head
    for unsupported in (
        "--help",
        "HEAD~1",
        "base..updated",
        "HEAD:config/auth.py",
        "@{1}",
        "refs/remotes/x",
    ):
        with pytest.raises(InvalidRevision):
            service.resolve_revision(root, unsupported)
    with pytest.raises(RevisionNotFound):
        service.resolve_revision(root, "does-not-exist")
    blob = git(demo, "rev-parse", "HEAD:config/auth.py")
    git(demo, "tag", "blob-tag", blob)
    with pytest.raises(RevisionNotFound):
        service.resolve_revision(root, "blob-tag")


def test_sha256_repository(tmp_path: Path) -> None:
    git(tmp_path, "init", "--template=", "--object-format=sha256", "--initial-branch=main")
    git(tmp_path, "commit", "--allow-empty", "--no-gpg-sign", "-m", "SHA-256 root")
    service = RepositoryService({"sha256": tmp_path})
    head = git(tmp_path, "rev-parse", "HEAD")
    assert len(head) == 64
    assert service.resolve_revision(service.open("sha256"), head) == head
    assert ChangeService(service).compare("sha256", "HEAD", "main").files == []


def test_history_records_both_merge_parents(demo: Path, service: RepositoryService) -> None:
    git(demo, "checkout", "-b", "side", "base")
    git(demo, "commit", "--allow-empty", "--no-gpg-sign", "-m", "Side")
    side = git(demo, "rev-parse", "HEAD")
    git(demo, "checkout", "main")
    previous = git(demo, "rev-parse", "HEAD")
    git(demo, "merge", "--no-ff", "--no-gpg-sign", "-m", "Merge fixture", "side")
    [merge] = service.history("demo", "HEAD", 1).commits
    assert merge.parents == [previous, side]
    offset = merge.timestamp.utcoffset()
    assert offset is not None and offset.total_seconds() == 19800


def test_comparison_and_pinned_reads_leave_dirty_worktree_untouched(
    demo: Path,
    service: RepositoryService,
) -> None:
    source = demo / "config" / "auth.py"
    source.write_text("TOKEN_EXPIRY_MINUTES = 999\n", encoding="utf-8")
    (demo / "dirty.txt").write_text("untracked", encoding="utf-8")
    before = git(demo, "status", "--porcelain=v1")
    index = (demo / ".git" / "index").read_bytes()
    all_files = service.files("demo", "updated", 0, 1)
    assert len(all_files.files) == 1 and all_files.next_offset == 1
    next_page = service.files("demo", all_files.commit_sha, 1, 200)
    assert next_page.commit_sha == all_files.commit_sha and next_page.next_offset is None

    result = ChangeService(service).compare("demo", "base", "updated")
    assert result.base_sha == git(demo, "rev-parse", "base")
    assert result.head_sha == all_files.commit_sha
    by_path = {f.new_path or f.old_path: f for f in result.files}
    assert len(by_path) == result.summary.files_changed == 6
    assert by_path["src/legacy.py"].status == ChangeStatus.DELETED
    assert by_path["src/legacy.py"].removed_lines == 2
    rename = by_path["src/new_name.py"]
    assert rename.status == ChangeStatus.RENAMED and rename.old_path == "src/old_name.py"
    assert rename.similarity is not None and 50 <= rename.similarity < 100
    assert rename.added_lines == rename.removed_lines == 1
    doc = by_path["docs/release notes.md"]
    assert doc.status == ChangeStatus.ADDED and doc.category == FileCategory.DOCUMENTATION
    assert doc.hunks[0].old_count == 0 and doc.hunks[0].lines[0].new_line == 1
    change = by_path["config/auth.py"]
    assert change.status == ChangeStatus.MODIFIED and change.category == FileCategory.SOURCE_CODE
    assert [(line.kind, line.old_line, line.new_line) for line in change.hunks[0].lines] == [
        (LineKind.REMOVED, 1, None),
        (LineKind.ADDED, None, 1),
    ]
    hunks = by_path["src/multiple.py"].hunks
    assert len(hunks) == 2
    assert [
        line.new_line for hunk in hunks for line in hunk.lines if line.kind == LineKind.ADDED
    ] == [2, 24]
    assert "docs/authentication.md" not in by_path
    assert (
        service.file("demo", result.base_sha, "config/auth.py").content
        == "TOKEN_EXPIRY_MINUTES = 60\n"
    )
    assert (
        service.file("demo", result.head_sha, "config/auth.py").content
        == "TOKEN_EXPIRY_MINUTES = 15\n"
    )
    assert service.file("demo", result.head_sha, "src/multiple.py", 23, 24).content == (
        "VALUE_23 = 23\nVALUE_24 = 240\n"
    )
    assert source.read_text(encoding="utf-8") == "TOKEN_EXPIRY_MINUTES = 999\n"
    assert before == git(demo, "status", "--porcelain=v1")
    assert (demo / ".git" / "index").read_bytes() == index


def test_binary_empty_oversized_and_unicode_snapshots(
    demo: Path, service: RepositoryService
) -> None:
    (demo / "blank.md").touch()
    (demo / "café note.md").write_bytes("entrée\r\nfinal".encode())
    (demo / "binary.dat").write_bytes(b"\x00\xff")
    (demo / "large.py").write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    git(demo, "add", "--all")
    git(demo, "commit", "--no-gpg-sign", "-m", "Add unusual files")
    empty = service.file("demo", "HEAD", "blank.md")
    assert empty.content == "" and empty.total_lines == 0
    assert service.file("demo", "HEAD", "café note.md").content == "entrée\r\nfinal"
    assert service.file("demo", "HEAD", "binary.dat").status == ContentStatus.BINARY
    assert service.file("demo", "HEAD", "large.py").status == ContentStatus.TOO_LARGE
    with pytest.raises(SnapshotFileNotFound):
        service.file("demo", "base", "blank.md")
    with pytest.raises(InvalidSnapshotPath):
        service.file("demo", "HEAD", "café note.md", 1, 8)
    for path in ("../secret", "/absolute", "D:/private", "a\\b", "a/../b", ".git/config"):
        with pytest.raises(InvalidSnapshotPath):
            service.file("demo", "HEAD", path)

    changes = {
        f.new_path: f for f in ChangeService(service).compare("demo", "updated", "HEAD").files
    }
    assert changes["blank.md"].diff_status == DiffStatus.NO_TEXT_CHANGE
    assert changes["binary.dat"].diff_status == DiffStatus.BINARY
    assert changes["large.py"].diff_status == DiffStatus.TOO_LARGE
    assert [line.has_newline for line in changes["café note.md"].hunks[0].lines] == [True, False]


def test_unsupported_objects_type_change_and_mode_only(
    demo: Path, service: RepositoryService
) -> None:
    git(demo, "update-index", "--chmod=+x", "src/internal.py")
    blob = git(demo, "rev-parse", "HEAD:config/auth.py")
    head = git(demo, "rev-parse", "HEAD")
    git(demo, "update-index", "--add", "--cacheinfo", f"120000,{blob},config/auth.py")
    git(demo, "update-index", "--add", "--cacheinfo", f"160000,{head},vendor/external")
    git(demo, "commit", "--no-gpg-sign", "-m", "Change type, permissions and submodule pointer")
    assert service.file("demo", "HEAD", "config/auth.py").file.kind == ObjectKind.SYMLINK
    assert service.file("demo", "HEAD", "vendor/external").file.kind == ObjectKind.SUBMODULE
    assert service.file("demo", "HEAD", "vendor/external").status == ContentStatus.UNSUPPORTED
    changes = {
        f.new_path: f for f in ChangeService(service).compare("demo", "updated", "HEAD").files
    }
    assert changes["config/auth.py"].status == ChangeStatus.TYPE_CHANGED
    assert changes["config/auth.py"].diff_status == DiffStatus.UNSUPPORTED
    assert changes["vendor/external"].diff_status == DiffStatus.UNSUPPORTED
    assert changes["src/internal.py"].diff_status == DiffStatus.NO_TEXT_CHANGE
    assert changes["src/internal.py"].old_mode != changes["src/internal.py"].new_mode


def test_change_and_detail_limits(
    demo: Path, service: RepositoryService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.changes.change_service.MAX_PATCH_BYTES", 1)
    changes = ChangeService(service).compare("demo", "base", "updated")
    assert not changes.summary.files_with_line_counts
    assert all(f.diff_status == DiffStatus.BUDGET_EXCEEDED for f in changes.files)

    monkeypatch.setattr("app.changes.change_service.MAX_RENAME_BYTES", 1)
    changes = ChangeService(service).compare("demo", "base", "updated")
    assert changes.rename_threshold == 100
    assert all(f.status != ChangeStatus.RENAMED for f in changes.files)

    monkeypatch.setattr("app.changes.change_service.MAX_CHANGED_PATHS", 1)
    with pytest.raises(RepositoryLimitExceeded):
        ChangeService(service).compare("demo", "base", "updated")


def test_demo_refuses_existing_directory(demo: Path) -> None:
    before = git(demo, "rev-parse", "HEAD")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(demo)],
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 2 and git(demo, "rev-parse", "HEAD") == before


def test_repository_api_is_disabled_by_default_and_in_production(demo: Path) -> None:
    for settings in (
        Settings(environment="test", repository_api_enabled=False),
        Settings(
            environment="production", repository_api_enabled=True, repositories={"demo": demo}
        ),
    ):
        with TestClient(create_app(settings)) as client:
            assert client.get("/api/v1/repositories").status_code == 404


def test_repository_api_contracts_and_safe_errors(
    demo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DELTARAG_ENVIRONMENT", "test")
    monkeypatch.setenv("DELTARAG_REPOSITORY_API_ENABLED", "true")
    monkeypatch.setenv(
        "DELTARAG_REPOSITORIES",
        json.dumps(
            {
                "demo": os.fspath(demo),
                "offline": os.fspath(tmp_path / "private-directory"),
            }
        ),
    )
    with TestClient(create_app()) as client:
        prefix = "/api/v1/repositories"
        assert client.get(prefix).json()[0] == {"repository_id": "demo", "name": "demo"}
        assert client.get(prefix + "/demo").json()["branch"] == "main"
        assert client.get(prefix + "/demo/commits", params={"limit": 1}).status_code == 200
        page = client.get(prefix + "/demo/files", params={"revision": "base", "limit": 1})
        assert page.status_code == 200 and page.json()["next_offset"] == 1
        file = client.get(
            prefix + "/demo/file", params={"revision": "base", "path": "config/auth.py"}
        )
        assert file.status_code == 200 and file.json()["content"] == "TOKEN_EXPIRY_MINUTES = 60\n"
        comparison = client.post(
            prefix + "/demo/compare", json={"base_revision": "base", "head_revision": "updated"}
        )
        assert comparison.status_code == 200 and comparison.json()["summary"]["files_changed"] == 6
        assert prefix + "/{repository_id}/compare" in client.get("/openapi.json").json()["paths"]

        absent = client.get(prefix + "/unknown")
        assert (
            absent.status_code == 404 and absent.json()["error"]["code"] == "repository_not_found"
        )
        private = client.get(prefix + "/offline")
        assert private.status_code == 503 and "private-directory" not in private.text
        assert client.get(prefix + "/demo/commits", params={"limit": 101}).status_code == 422
        assert client.get(prefix + "/demo/file", params={"path": "../secret"}).status_code == 422
        assert (
            client.post(prefix + "/demo/compare", json={"base_revision": "base"}).status_code == 422
        )
        assert (
            client.post(
                prefix + "/demo/compare", json={"base_revision": "--help", "head_revision": "HEAD"}
            ).status_code
            == 422
        )
