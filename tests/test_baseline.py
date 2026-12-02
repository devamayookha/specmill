"""Tests for baseline execution and evidence collection."""

import json
import subprocess
from pathlib import Path

import pytest

from specmill.baseline import (
    BaselineExecutionError,
    run_baseline,
)


EXPECTED_REMOTE = "https://github.com/pallets/click.git"


def create_test_repository(tmp_path, test_content):
    """Create a temporary Git repository with a sample pytest test."""
    repo = tmp_path / "target_repo"
    repo.mkdir()

    (repo / "tests").mkdir()

    (repo / "tests" / "test_sample.py").write_text(
        test_content,
        encoding="utf-8",
    )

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
    git("add", ".")
    git("commit", "-m", "Initial test repository")

    commit = git("rev-parse", "HEAD").stdout.strip()
    git("remote", "add", "origin", EXPECTED_REMOTE)

    return repo, commit


def test_successful_baseline_creates_evidence(tmp_path):
    repo, commit = create_test_repository(
        tmp_path,
        "def test_sample():\n    assert 2 + 2 == 4\n",
    )

    evidence_dir = tmp_path / "evidence"

    report = run_baseline(
        repository_path=repo,
        base_commit=commit,
        output_dir=evidence_dir,
    )

    assert report.status == "PASS"
    assert report.exit_code == 0
    assert report.repository_clean_after is True
    assert report.duration_seconds >= 0

    assert (evidence_dir / Path(report.log_path).name).is_file()
    assert (evidence_dir / Path(report.report_path).name).is_file()

    saved_report = json.loads(
        Path(report.report_path).read_text(encoding="utf-8")
    )

    assert saved_report["status"] == "PASS"
    assert saved_report["base_commit"] == commit


def test_failing_baseline_is_reported(tmp_path):
    repo, commit = create_test_repository(
        tmp_path,
        "def test_sample():\n    assert 2 + 2 == 5\n",
    )

    report = run_baseline(
        repository_path=repo,
        base_commit=commit,
        output_dir=tmp_path / "evidence",
    )

    assert report.status == "FAIL"
    assert report.exit_code != 0
    assert report.repository_clean_after is True
    assert Path(report.log_path).is_file()
    assert Path(report.report_path).is_file()


def test_rejects_evidence_directory_inside_repository(tmp_path):
    repo, commit = create_test_repository(
        tmp_path,
        "def test_sample():\n    assert True\n",
    )

    with pytest.raises(
        BaselineExecutionError,
        match="outside the target repository",
    ):
        run_baseline(
            repository_path=repo,
            base_commit=commit,
            output_dir=repo / "evidence",
        )