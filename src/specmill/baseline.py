"""Baseline test execution and evidence collection."""
import os
import json
import subprocess
import sys
import time

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from specmill.repository import (
    RepositoryVerificationError,
    verify_repository,
)


class BaselineExecutionError(Exception):
    """Raised when baseline execution cannot be started."""


@dataclass(frozen=True)
class BaselineReport:
    """Results of a repository baseline test run."""

    status: str
    repository: str
    base_commit: str
    command: list[str]
    exit_code: int | None
    duration_seconds: float
    repository_clean_after: bool
    log_path: str
    report_path: str


def _decode_output(value: str | bytes | None) -> str:
    """Convert subprocess output into text."""
    if value is None:
        return ""

    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")

    return value


def run_baseline(
    repository_path: str | Path,
    base_commit: str,
    output_dir: str | Path,
    expected_remote: str = "https://github.com/pallets/click.git",
    timeout_seconds: int = 1800,
) -> BaselineReport:
    """
    Verify a repository and execute its existing pytest suite.

    Test logs and JSON evidence are stored outside the target repository.
    """

    # Verify repository identity and starting state.
    verification = verify_repository(
        repository_path=repository_path,
        base_commit=base_commit,
        expected_remote=expected_remote,
    )

    repository_root = verification.root
    evidence_dir = Path(output_dir).expanduser().resolve()

    # Never write evidence inside the target repository.
    try:
        evidence_dir.relative_to(repository_root)
    except ValueError:
        pass
    else:
        raise BaselineExecutionError(
            "Evidence directory must be outside the target repository."
        )

    evidence_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    log_path = evidence_dir / f"baseline_{timestamp}.log"
    report_path = evidence_dir / f"baseline_{timestamp}.json"

    # Click's pyproject.toml excludes stress tests through addopts.
    # Using python -m pytest preserves that repository configuration.
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-v",
        "--tb=short",
        "-p",
        "no:cacheprovider",
    ]

    start_time = time.perf_counter()

    exit_code = None
    status = "FAIL"
    stdout = ""
    stderr = ""

    test_env = os.environ.copy()
    test_env["PYTHONDONTWRITEBYTECODE"] = "1"

    try:
        result = subprocess.run(
            command,
            cwd=repository_root,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
            env=test_env,
        )

        exit_code = result.returncode
        stdout = result.stdout
        stderr = result.stderr

        status = "PASS" if exit_code == 0 else "FAIL"

    except subprocess.TimeoutExpired as exc:
        stdout = _decode_output(exc.stdout)
        stderr = _decode_output(exc.stderr)
        stderr += (
            f"\nBaseline execution exceeded "
            f"the {timeout_seconds}-second timeout."
        )
        status = "TIMEOUT"

    except OSError as exc:
        stderr = f"Could not start the test process: {exc}"
        status = "ERROR"

    duration = round(time.perf_counter() - start_time, 3)

    # Check that test execution did not modify the target repository.
    repository_clean_after = False

    try:
        verify_repository(
            repository_path=repository_root,
            base_commit=base_commit,
            expected_remote=expected_remote,
        )
        repository_clean_after = True

    except RepositoryVerificationError as exc:
        stderr += f"\nPost-execution repository check failed: {exc}"
        status = "FAIL"

    report = BaselineReport(
        status=status,
        repository=str(repository_root),
        base_commit=base_commit,
        command=command,
        exit_code=exit_code,
        duration_seconds=duration,
        repository_clean_after=repository_clean_after,
        log_path=str(log_path),
        report_path=str(report_path),
    )

    # Preserve complete execution evidence.
    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"Status: {status}\n")
        log_file.write(f"Repository: {repository_root}\n")
        log_file.write(f"Base commit: {base_commit}\n")
        log_file.write(f"Command: {json.dumps(command)}\n")
        log_file.write(f"Duration: {duration} seconds\n")
        log_file.write(f"Exit code: {exit_code}\n")
        log_file.write(
            f"Repository clean after execution: "
            f"{repository_clean_after}\n"
        )
        log_file.write("\n========== STDOUT ==========\n")
        log_file.write(stdout)
        log_file.write("\n========== STDERR ==========\n")
        log_file.write(stderr)

    with report_path.open("w", encoding="utf-8") as report_file:
        json.dump(asdict(report), report_file, indent=4)

    return report