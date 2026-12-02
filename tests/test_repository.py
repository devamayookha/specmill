"""Tests for repository identity and integrity verification."""

import subprocess

import pytest

from specmill.repository import (
    RepositoryVerificationError,
    verify_repository,
)


EXPECTED_REMOTE = "https://github.com/pallets/click.git"


def create_git_repo(tmp_path, remote=EXPECTED_REMOTE):
    """Create a temporary Git repository for testing."""
    repo = tmp_path / "repository"
    repo.mkdir()

    def git(*args):
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )

    git("init", "-q")
    git("config", "user.name", "SpecMill Tests")
    git("config", "user.email", "tests@specmill.local")

    (repo / "README.md").write_text(
        "# Test repository\n",
        encoding="utf-8",
    )

    git("add", "README.md")
    git("commit", "-m", "Initial commit")

    commit = git("rev-parse", "HEAD").stdout.strip()

    git("remote", "add", "origin", remote)

    return repo, commit


def test_verifies_valid_repository(tmp_path):
    repo, commit = create_git_repo(tmp_path)

    result = verify_repository(repo, commit)

    assert result.head_commit == commit
    assert result.base_commit == commit
    assert result.working_tree_clean is True
    assert result.root == repo.resolve()


def test_rejects_wrong_remote(tmp_path):
    repo, commit = create_git_repo(
        tmp_path,
        remote="https://github.com/example/other-project.git",
    )

    with pytest.raises(
        RepositoryVerificationError,
        match="Unexpected repository remote",
    ):
        verify_repository(repo, commit)


def test_rejects_head_different_from_base_commit(tmp_path):
    repo, original_commit = create_git_repo(tmp_path)

    (repo / "README.md").write_text(
        "# Updated repository\n",
        encoding="utf-8",
    )

    subprocess.run(
        ["git", "add", "README.md"],
        cwd=repo,
        check=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "Second commit"],
        cwd=repo,
        check=True,
    )

    with pytest.raises(
        RepositoryVerificationError,
        match="HEAD does not match",
    ):
        verify_repository(repo, original_commit)


def test_rejects_dirty_working_tree(tmp_path):
    repo, commit = create_git_repo(tmp_path)

    (repo / "README.md").write_text(
        "# Modified repository\n",
        encoding="utf-8",
    )

    with pytest.raises(
        RepositoryVerificationError,
        match="working tree is not clean",
    ):
        verify_repository(repo, commit)


def test_rejects_invalid_commit_sha(tmp_path):
    repo, _ = create_git_repo(tmp_path)

    with pytest.raises(
        RepositoryVerificationError,
        match="40-character Git SHA",
    ):
        verify_repository(repo, "invalid-sha")


def test_rejects_missing_repository(tmp_path):
    missing_path = tmp_path / "does-not-exist"

    with pytest.raises(
        RepositoryVerificationError,
        match="does not exist",
    ):
        verify_repository(missing_path, "a" * 40)