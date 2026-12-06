"""Deterministic Harbor task-package generation for Click."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from specmill.task_artifacts import TaskArtifacts, TaskArtifactError


class TaskPackagingError(RuntimeError):
    """Raised when a Harbor task package cannot be generated."""


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _toml_array(values) -> str:
    return "[" + ", ".join(_toml_string(value) for value in values) + "]"


def _render_task_toml(artifacts: TaskArtifacts) -> str:
    return f'''schema_version = "1.4"
artifacts = ["/app/src/click"]

[task]
name = {_toml_string("specmill/" + artifacts.task_id)}
version = "1.0.0"
description = {_toml_string(artifacts.title)}
authors = {_toml_array(artifacts.authors)}
keywords = {_toml_array(artifacts.keywords)}

[metadata]
repository = {_toml_string(artifacts.repository_url)}
base_commit = {_toml_string(artifacts.base_commit)}

[verifier]
timeout_sec = 600.0
environment_mode = "separate"
collect = []

[verifier.environment]
network_mode = "no-network"
build_timeout_sec = 600.0

[verifier.env]

[agent]
timeout_sec = 600.0

[environment]
network_mode = "public"
build_timeout_sec = 600.0
os = "linux"
mcp_servers = []

[environment.env]

[solution.env]
'''


def _environment_dockerfile(artifacts: TaskArtifacts) -> str:
    return f'''FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

ARG REPOSITORY_URL={artifacts.repository_url}
ARG BASE_COMMIT={artifacts.base_commit}

RUN apt-get update && apt-get install -y --no-install-recommends \\
    git \\
    ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init . \\
    && git remote add origin "${{REPOSITORY_URL}}" \\
    && git fetch --depth 1 origin "${{BASE_COMMIT}}" \\
    && git checkout --detach FETCH_HEAD \\
    && test "$(git rev-parse HEAD)" = "${{BASE_COMMIT}}"

RUN python -m pip install --no-cache-dir pytest==8.4.1
'''


_TEST_RUNNER = r'''"""Run feature and regression tests and calculate the Harbor reward."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEST_ROOT = Path(__file__).resolve().parent
LOG_ROOT = Path("/logs/verifier")


def load_manifest(name):
    path = TEST_ROOT / name
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, list) or not data:
        raise ValueError(f"{name} must contain a non-empty JSON array.")

    for item in data:
        if not isinstance(item, str) or "::" not in item:
            raise ValueError(f"Invalid pytest node ID in {name}: {item!r}")

        relative_path = item.split("::", 1)[0]
        resolved = (TEST_ROOT / relative_path).resolve()

        if not resolved.is_relative_to(TEST_ROOT.resolve()):
            raise ValueError(f"Test path escapes tests directory: {item}")

        if not resolved.is_file():
            raise FileNotFoundError(f"Test file not found: {resolved}")

    return data


def run_suite(name, node_ids):
    report = LOG_ROOT / f"{name}.xml"
    log = LOG_ROOT / f"{name}.log"

    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--junitxml",
        str(report),
        *[
            str(TEST_ROOT / node.split("::", 1)[0]) + "::" + node.split("::", 1)[1]
            for node in node_ids
        ],
    ]

    print(f"\nRunning {name}: {len(node_ids)} tests", flush=True)

    result = subprocess.run(
        command,
        cwd=TEST_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    output = result.stdout + "\n" + result.stderr
    print(output, flush=True)
    log.write_text(output, encoding="utf-8")

    if not report.is_file():
        raise RuntimeError(f"Pytest did not produce {report}")

    root = ET.parse(report).getroot()
    cases = root.findall(".//testcase")

    total = len(cases)
    failed = sum(
        1 for case in cases
        if case.find("failure") is not None or case.find("error") is not None
    )
    skipped = sum(1 for case in cases if case.find("skipped") is not None)
    passed = total - failed - skipped

    return {
        "exit_code": result.returncode,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
    }


def main():
    LOG_ROOT.mkdir(parents=True, exist_ok=True)
    reward_path = LOG_ROOT / "reward.txt"

    try:
        regression_ids = load_manifest("pass_to_pass.json")
        feature_ids = load_manifest("fail_to_pass.json")

        regression = run_suite("regression", regression_ids)
        feature = run_suite("feature", feature_ids)

        regression_valid = (
            regression["exit_code"] == 0
            and regression["total"] > 0
            and regression["failed"] == 0
            and regression["skipped"] == 0
        )

        # Pytest exit code 1 is expected when feature assertions fail
        # during NOP validation. Codes 2-5 indicate other failures.
        feature_valid = (
            feature["exit_code"] in (0, 1)
            and feature["total"] > 0
        )

        if not regression_valid or not feature_valid:
            reward = 0.0
        else:
            reward = feature["passed"] / feature["total"]

        summary = {
            "regression": regression,
            "feature": feature,
            "reward": round(reward, 4),
        }

        (LOG_ROOT / "summary.json").write_text(
            json.dumps(summary, indent=2),
            encoding="utf-8",
        )
        reward_path.write_text(f"{reward:.4f}\n", encoding="utf-8")

        print("\nVALIDATION SUMMARY")
        print(json.dumps(summary, indent=2))

    except Exception as exc:
        reward_path.write_text("0.0\n", encoding="utf-8")
        print(f"VERIFIER ERROR: {type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
'''


def _tests_dockerfile() -> str:
    return '''FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

RUN python -m pip install --no-cache-dir pytest==8.4.1
RUN mkdir -p /app/src /logs/verifier

WORKDIR /

COPY . /tests/
'''


def _write_text(root: Path, relative: str, content: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def _write_json(root: Path, relative: str, content) -> None:
    _write_text(
        root,
        relative,
        json.dumps(content, indent=2, ensure_ascii=False) + "\n",
    )


def _validate_package(root: Path, artifacts: TaskArtifacts) -> None:
    required = (
        "instruction.md",
        "README.md",
        "task.toml",
        "environment/Dockerfile",
        "solution/reference.patch",
        "solution/solve.sh",
        "tests/Dockerfile",
        "tests/run_tests.py",
        "tests/test.sh",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
    )

    for relative in required:
        if not (root / relative).is_file():
            raise TaskPackagingError(f"Generated package is missing {relative}")

    for manifest_name, expected in (
        ("fail_to_pass.json", list(artifacts.fail_to_pass)),
        ("pass_to_pass.json", list(artifacts.pass_to_pass)),
    ):
        actual = json.loads((root / "tests" / manifest_name).read_text("utf-8"))
        if actual != expected:
            raise TaskPackagingError(f"{manifest_name} does not match its input.")

    for relative in (*artifacts.feature_tests, *artifacts.regression_tests,
                     *artifacts.support_files):
        if not (root / "tests" / relative).is_file():
            raise TaskPackagingError(f"Generated test file is missing: {relative}")

    if (root / "tests" / "__pycache__").exists():
        raise TaskPackagingError("Temporary Python cache files are not permitted.")


def build_harbor_task(
    artifacts: TaskArtifacts,
    output_dir: str | Path,
) -> Path:
    """Build one clean Harbor task package without overwriting existing data."""

    try:
        artifacts.validate()
    except TaskArtifactError as exc:
        raise TaskPackagingError(f"Invalid task artifacts: {exc}") from exc

    destination = Path(output_dir).expanduser().resolve()

    if destination.exists():
        raise TaskPackagingError(
            f"Output already exists; refusing to overwrite: {destination}"
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(
        prefix=f".{artifacts.task_id}-staging-",
        dir=destination.parent,
    ))

    try:
        _write_text(staging, "instruction.md", artifacts.instruction.rstrip() + "\n")

        readme = (
            f"# {artifacts.title}\n\n"
            f"Generated by SpecMill for the Click repository.\n\n"
            f"- Task ID: `{artifacts.task_id}`\n"
            f"- Repository: `{artifacts.repository_url}`\n"
            f"- Base commit: `{artifacts.base_commit}`\n"
            f"- Feature tests: {len(artifacts.fail_to_pass)}\n"
            f"- Regression tests: {len(artifacts.pass_to_pass)}\n\n"
            "The reference implementation is in `solution/reference.patch`.\n"
            "Harbor validation must be performed before treating this task as qualified.\n"
        )
        _write_text(staging, "README.md", readme)
        _write_text(staging, "task.toml", _render_task_toml(artifacts))

        _write_text(
            staging,
            "environment/Dockerfile",
            _environment_dockerfile(artifacts),
        )

        _write_text(
            staging,
            "solution/reference.patch",
            artifacts.reference_patch.rstrip() + "\n",
        )
        _write_text(
            staging,
            "solution/solve.sh",
            "#!/bin/bash\n"
            "set -euo pipefail\n\n"
            "cd /app\n"
            "git apply --check /solution/reference.patch\n"
            "git apply /solution/reference.patch\n"
            'echo "Reference implementation applied."\n',
        )

        _write_text(staging, "tests/Dockerfile", _tests_dockerfile())
        _write_text(staging, "tests/run_tests.py", _TEST_RUNNER)
        _write_text(
            staging,
            "tests/test.sh",
            "#!/bin/bash\nset -euo pipefail\n\npython /tests/run_tests.py\n",
        )
        _write_json(staging, "tests/fail_to_pass.json", list(artifacts.fail_to_pass))
        _write_json(staging, "tests/pass_to_pass.json", list(artifacts.pass_to_pass))

        for relative, content in artifacts.feature_tests.items():
            _write_text(staging, "tests/" + relative, content)

        for relative, content in artifacts.regression_tests.items():
            _write_text(staging, "tests/" + relative, content)

        for relative, content in artifacts.support_files.items():
            _write_text(staging, "tests/" + relative, content)

        _write_text(
            staging,
            ".gitignore",
            "__pycache__/\n*.py[cod]\n.pytest_cache/\n",
        )

        _validate_package(staging, artifacts)

        # Set executable bits for Linux containers.
        for relative in ("solution/solve.sh", "tests/test.sh"):
            path = staging / relative
            path.chmod(path.stat().st_mode | 0o111)

        if destination.exists():
            raise TaskPackagingError(
                f"Output appeared during generation: {destination}"
            )

        os.replace(staging, destination)
        return destination

    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
