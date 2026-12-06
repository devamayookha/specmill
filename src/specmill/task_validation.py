"""Isolated NOP and Oracle validation for generated implementations."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from specmill.task_generation import GeneratedImplementation


class TaskValidationError(RuntimeError):
    """Raised when a generated implementation fails qualification."""


@dataclass(frozen=True)
class SuiteResult:
    exit_code: int
    total: int
    passed: int
    failed: int
    errors: int
    skipped: int
    log_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GeneratedTaskValidation:
    feature_tests: dict[str, str]
    feature_node_ids: tuple[str, ...]
    nop_regression: SuiteResult
    nop_feature: SuiteResult
    oracle_regression: SuiteResult
    oracle_feature: SuiteResult
    changed_source_files: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature_test_count": len(self.feature_node_ids),
            "feature_node_ids": list(self.feature_node_ids),
            "nop_regression": self.nop_regression.to_dict(),
            "nop_feature": self.nop_feature.to_dict(),
            "oracle_regression": self.oracle_regression.to_dict(),
            "oracle_feature": self.oracle_feature.to_dict(),
            "changed_source_files": list(self.changed_source_files),
            "nop_qualified": True,
            "oracle_qualified": True,
        }


def _run_git(repository: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        raise TaskValidationError(
            f"Git command failed: {' '.join(arguments)}\n"
            f"{result.stderr.strip()}"
        )

    return result.stdout.strip()


def _safe_test_path(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or value.startswith("/")
    ):
        raise TaskValidationError(f"Unsafe generated test path: {value!r}")

    path = PurePosixPath(value)

    if (
        path.is_absolute()
        or path.as_posix() != value
        or any(part in ("", ".", "..") for part in path.parts)
        or path.suffix != ".py"
        or not path.name.startswith("test_")
        or "__pycache__" in path.parts
    ):
        raise TaskValidationError(f"Unsafe generated test path: {value!r}")

    return value


def _safe_source_path(value: str) -> str:
    """Validate a repository-relative Python implementation path."""

    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or value.startswith("/")
    ):
        raise TaskValidationError(f"Unsafe implementation path: {value!r}")

    path = PurePosixPath(value)

    if (
        path.is_absolute()
        or path.as_posix() != value
        or any(part in ("", ".", "..") for part in path.parts)
        or path.suffix != ".py"
        or "__pycache__" in path.parts
    ):
        raise TaskValidationError(f"Unsafe implementation path: {value!r}")

    return value


def _rebase_feature_tests(
    candidate_id: str,
    implementation: GeneratedImplementation,
) -> tuple[dict[str, str], tuple[str, ...]]:
    """Put generated tests in a unique namespace under the test root."""

    slug = re.sub(
        r"[^a-z0-9]+",
        "-",
        candidate_id.lower(),
    ).strip("-")

    if not slug:
        raise TaskValidationError("Candidate ID cannot form a test namespace.")

    prefix = PurePosixPath("specmill_generated") / slug
    path_map: dict[str, str] = {}

    for original_path in implementation.feature_tests:
        safe_path = _safe_test_path(original_path)
        path_map[safe_path] = (prefix / safe_path).as_posix()

    if not implementation.feature_node_ids:
        raise TaskValidationError("Generated feature node IDs are empty.")

    node_ids: list[str] = []

    for node_id in implementation.feature_node_ids:
        if not isinstance(node_id, str) or "::" not in node_id:
            raise TaskValidationError(f"Invalid feature node ID: {node_id!r}")

        path, test_name = node_id.split("::", 1)

        if path not in path_map or not test_name.strip():
            raise TaskValidationError(
                f"Feature node ID references an unknown test: {node_id}"
            )

        node_ids.append(f"tests/{path_map[path]}::{test_name}")

    return (
        {path_map[path]: content for path, content in implementation.feature_tests.items()},
        tuple(node_ids),
    )


def _normalise_regression_ids(
    node_ids: list[str] | tuple[str, ...],
) -> tuple[str, ...]:
    if not node_ids:
        raise TaskValidationError("At least one regression test is required.")

    result: list[str] = []

    for node_id in node_ids:
        if not isinstance(node_id, str) or "::" not in node_id:
            raise TaskValidationError(
                f"Invalid regression test node ID: {node_id!r}"
            )

        path, test_name = node_id.split("::", 1)

        # Capability inventory IDs append @<source-line>.
        test_name = test_name.split("@", 1)[0]

        if not path.startswith("tests/") or not test_name.strip():
            raise TaskValidationError(
                f"Invalid repository regression test: {node_id!r}"
            )

        result.append(f"{path}::{test_name}")

    if len(result) != len(set(result)):
        raise TaskValidationError("Regression test IDs contain duplicates.")

    return tuple(result)


def _run_suite(
    worktree: Path,
    node_ids: tuple[str, ...],
    label: str,
    log_directory: Path,
    timeout_seconds: int,
) -> SuiteResult:
    log_directory.mkdir(parents=True, exist_ok=True)

    xml_path = log_directory / f"{label}.xml"
    log_path = log_directory / f"{label}.log"

    environment = os.environ.copy()
    source_root = str(worktree / "src")

    existing_pythonpath = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = (
        source_root
        if not existing_pythonpath
        else source_root + os.pathsep + existing_pythonpath
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"

    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--tb=short",
        "--junitxml",
        str(xml_path),
        *node_ids,
    ]

    try:
        result = subprocess.run(
            command,
            cwd=worktree,
            env=environment,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        output = (
            (exc.stdout or "")
            + "\n"
            + (exc.stderr or "")
            + "\nVALIDATION TIMEOUT\n"
        )
        log_path.write_text(output, encoding="utf-8")
        raise TaskValidationError(
            f"{label} exceeded {timeout_seconds} seconds."
        ) from exc

    output = result.stdout + "\n" + result.stderr
    log_path.write_text(output, encoding="utf-8")

    if not xml_path.is_file():
        raise TaskValidationError(
            f"{label} did not produce a JUnit XML report. "
            f"Inspect {log_path}"
        )

    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        raise TaskValidationError(
            f"{label} produced invalid JUnit XML."
        ) from exc

    cases = root.findall(".//testcase")

    failures = sum(
        case.find("failure") is not None
        for case in cases
    )
    errors = sum(
        case.find("error") is not None
        for case in cases
    )
    skipped = sum(
        case.find("skipped") is not None
        for case in cases
    )
    total = len(cases)

    return SuiteResult(
        exit_code=result.returncode,
        total=total,
        passed=total - failures - errors - skipped,
        failed=failures,
        errors=errors,
        skipped=skipped,
        log_path=str(log_path),
    )


def _require_all_passed(result: SuiteResult, label: str) -> None:
    if (
        result.exit_code != 0
        or result.total == 0
        or result.passed != result.total
        or result.failed
        or result.errors
        or result.skipped
    ):
        raise TaskValidationError(
            f"{label} did not pass completely: {result.to_dict()}"
        )


def _require_nop_feature_failure(result: SuiteResult) -> None:
    # Every generated feature test must fail as an assertion/test failure
    # on the untouched baseline. Collection errors and skips are not valid.
    if (
        result.exit_code != 1
        or result.total == 0
        or result.passed != 0
        or result.failed != result.total
        or result.errors
        or result.skipped
    ):
        raise TaskValidationError(
            "NOP feature validation did not establish that every feature "
            f"test fails on baseline: {result.to_dict()}"
        )


def validate_generated_implementation(
    repository_path: str | Path,
    base_commit: str,
    candidate_id: str,
    allowed_paths: list[str],
    implementation: GeneratedImplementation,
    regression_node_ids: list[str] | tuple[str, ...],
    output_dir: str | Path,
    timeout_seconds: int = 300,
) -> GeneratedTaskValidation:
    """Validate an implementation on a disposable Git worktree.

    NOP:
      - selected regression tests must pass;
      - every generated feature test must fail.

    Oracle:
      - apply the generated patch;
      - every feature test must pass;
      - selected regression tests must still pass.
    """

    repository = Path(repository_path).expanduser().resolve()
    output = Path(output_dir).expanduser().resolve()

    if not repository.is_dir():
        raise TaskValidationError(f"Repository does not exist: {repository}")

    if timeout_seconds <= 0:
        raise TaskValidationError("timeout_seconds must be positive.")

    if not re.fullmatch(r"[0-9a-fA-F]{40}", base_commit):
        raise TaskValidationError("A full 40-character base commit is required.")

    try:
        output.relative_to(repository)
    except ValueError:
        pass
    else:
        raise TaskValidationError(
            "Validation evidence must be outside the target repository."
        )

    permitted = {
        _safe_source_path(path)
        for path in allowed_paths
    }

    if not permitted:
        raise TaskValidationError("At least one allowed implementation path is required.")

    regression_ids = _normalise_regression_ids(regression_node_ids)
    feature_files, feature_ids = _rebase_feature_tests(
        candidate_id,
        implementation,
    )

    slug = re.sub(
        r"[^a-z0-9]+",
        "-",
        candidate_id.lower(),
    ).strip("-")

    output.mkdir(parents=True, exist_ok=True)

    temporary_root = Path(tempfile.mkdtemp(prefix="specmill-validation-"))
    worktree = temporary_root / "repository"
    registered = False

    try:
        _run_git(repository, "worktree", "add", "--detach", str(worktree), base_commit)
        registered = True

        test_root = worktree / "tests"

        if not test_root.is_dir():
            raise TaskValidationError("Repository has no tests directory.")

        for relative, content in feature_files.items():
            destination = test_root / PurePosixPath(relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content.rstrip() + "\n", encoding="utf-8")

        nop_regression = _run_suite(
            worktree,
            regression_ids,
            "nop-regression",
            output,
            timeout_seconds,
        )
        _require_all_passed(nop_regression, "NOP regression suite")

        nop_feature = _run_suite(
            worktree,
            feature_ids,
            "nop-feature",
            output,
            timeout_seconds,
        )
        _require_nop_feature_failure(nop_feature)

        patch_path = temporary_root / "reference.patch"
        patch_path.write_text(
            implementation.reference_patch.rstrip() + "\n",
            encoding="utf-8",
        )

        _run_git(
            worktree,
            "apply",
            "--check",
            "--whitespace=error",
            str(patch_path),
        )
        _run_git(worktree, "apply", str(patch_path))

        changed_files = tuple(
            sorted(
                filter(
                    None,
                    _run_git(
                        worktree,
                        "diff",
                        "--name-only",
                        base_commit,
                    ).splitlines(),
                )
            )
        )

        if not changed_files:
            raise TaskValidationError("Reference patch changed no tracked files.")

        unexpected = set(changed_files) - permitted
        if unexpected:
            raise TaskValidationError(
                "Reference patch changed files outside affected_modules: "
                + ", ".join(sorted(unexpected))
            )

        oracle_feature = _run_suite(
            worktree,
            feature_ids,
            "oracle-feature",
            output,
            timeout_seconds,
        )
        _require_all_passed(oracle_feature, "Oracle feature suite")

        oracle_regression = _run_suite(
            worktree,
            regression_ids,
            "oracle-regression",
            output,
            timeout_seconds,
        )
        _require_all_passed(oracle_regression, "Oracle regression suite")

        return GeneratedTaskValidation(
            feature_tests=feature_files,
            feature_node_ids=feature_ids,
            nop_regression=nop_regression,
            nop_feature=nop_feature,
            oracle_regression=oracle_regression,
            oracle_feature=oracle_feature,
            changed_source_files=changed_files,
        )

    finally:
        if registered:
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(worktree)],
                cwd=repository,
                capture_output=True,
                text=True,
                check=False,
            )
            subprocess.run(
                ["git", "worktree", "prune"],
                cwd=repository,
                capture_output=True,
                text=True,
                check=False,
            )

        shutil.rmtree(temporary_root, ignore_errors=True)