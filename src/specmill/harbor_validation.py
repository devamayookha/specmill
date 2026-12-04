"""Run Harbor NOP and Oracle validation for a generated task package.

A package is qualified only when the NOP agent receives reward 0.0 with all
regression tests passing and all feature tests failing, and the Oracle agent
receives reward 1.0 with both suites passing.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any


class HarborValidationError(RuntimeError):
    """Raised when Harbor validation cannot be started or its evidence is invalid."""


def _resolve_harbor_executable() -> str:
    """Find Harbor in the active Python environment before consulting PATH."""

    scripts_dir = Path(sysconfig.get_path("scripts"))
    names = ("harbor.exe", "harbor") if os.name == "nt" else ("harbor",)

    candidates = [
        scripts_dir / name for name in names
    ] + [
        Path(sys.executable).resolve().parent / name for name in names
    ]

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    on_path = shutil.which("harbor")
    if on_path:
        return on_path

    raise HarborValidationError(
        "Harbor executable was not found in the active Python environment "
        "or PATH. Install it with: python -m pip install \"harbor==0.25.*\""
    )


def _read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HarborValidationError(f"Cannot read {label} at {path}: {exc}") from exc

    if not isinstance(value, dict):
        raise HarborValidationError(f"{label} must contain a JSON object: {path}")

    return value


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _extract_reward(result: dict[str, Any], agent: str) -> float:
    """Extract the agent reward from common Harbor result.json layouts."""

    values: list[float] = []
    stats = result.get("stats")
    if not isinstance(stats, dict):
        stats = {}

    evals = stats.get("evals")
    if isinstance(evals, dict):
        matching = [
            value for key, value in evals.items()
            if agent in str(key).lower()
        ]
        for item in matching:
            if isinstance(item, dict):
                number = _numeric(item.get("mean"))
                if number is not None:
                    values.append(number)
            else:
                number = _numeric(item)
                if number is not None:
                    values.append(number)

    metrics = result.get("metrics")
    metric_items = metrics.values() if isinstance(metrics, dict) else metrics
    if isinstance(metric_items, (list, tuple, type({}.values()))):
        for item in metric_items:
            if not isinstance(item, dict):
                continue
            metric_name = str(item.get("name", item.get("metric", ""))).lower()
            if metric_name in {"reward", "agent/reward"} or metric_name.endswith("/reward"):
                number = _numeric(item.get("mean", item.get("value")))
                if number is not None:
                    values.append(number)

    direct = _numeric(result.get("reward"))
    if direct is not None:
        values.append(direct)

    if not values:
        raise HarborValidationError(
            f"Could not locate a numeric reward for Harbor agent {agent!r}."
        )

    # Multiple Harbor result sections may expose the same reward. Conflicting
    # values indicate an ambiguous result and must not be silently accepted.
    if any(abs(value - values[0]) > 1e-9 for value in values[1:]):
        raise HarborValidationError(
            f"Conflicting reward values found for Harbor agent {agent!r}: {values}"
        )

    return values[0]


def _find_result_file(run_root: Path) -> Path:
    matches = sorted(run_root.rglob("result.json"))
    if len(matches) != 1:
        raise HarborValidationError(
            f"Expected exactly one Harbor result.json under {run_root}; "
            f"found {len(matches)}."
        )
    return matches[0]


def _find_verifier_summary(run_root: Path) -> tuple[Path, dict[str, Any]]:
    matches = sorted(
        path for path in run_root.rglob("summary.json")
        if path.parent.name.lower() == "verifier"
    )

    if len(matches) != 1:
        raise HarborValidationError(
            f"Expected exactly one verifier/summary.json under {run_root}; "
            f"found {len(matches)}."
        )

    path = matches[0]
    return path, _read_json_object(path, "Harbor verifier summary")


def _suite_counts(summary: dict[str, Any], suite: str) -> dict[str, int]:
    value = summary.get(suite)
    if not isinstance(value, dict):
        raise HarborValidationError(
            f"Verifier summary is missing the {suite!r} test-suite record."
        )

    result: dict[str, int] = {}
    for key in ("exit_code", "total", "passed", "failed", "skipped"):
        number = value.get(key)
        if isinstance(number, bool) or not isinstance(number, int):
            raise HarborValidationError(
                f"Verifier summary has an invalid {suite}.{key} value."
            )
        result[key] = number

    if result["total"] <= 0:
        raise HarborValidationError(f"The {suite} suite contains no tests.")

    if result["passed"] + result["failed"] + result["skipped"] != result["total"]:
        raise HarborValidationError(
            f"The {suite} suite counts do not add up to its total."
        )

    return result


def _qualify_mode(
    *,
    agent: str,
    process_exit_code: int,
    result: dict[str, Any],
    verifier_summary: dict[str, Any],
) -> dict[str, Any]:
    stats = result.get("stats")
    if not isinstance(stats, dict):
        stats = {}

    completed = stats.get("n_completed_trials")
    errored = stats.get("n_errored_trials")
    if (
        isinstance(completed, bool) or not isinstance(completed, int)
        or isinstance(errored, bool) or not isinstance(errored, int)
    ):
        raise HarborValidationError(
            "Harbor result is missing valid stats.n_completed_trials or "
            "stats.n_errored_trials fields."
        )

    reward = _extract_reward(result, agent)
    regression = _suite_counts(verifier_summary, "regression")
    feature = _suite_counts(verifier_summary, "feature")

    regression_pass = (
        regression["exit_code"] == 0
        and regression["passed"] == regression["total"]
        and regression["failed"] == 0
        and regression["skipped"] == 0
    )

    if agent == "nop":
        feature_pass = (
            feature["exit_code"] == 1
            and feature["failed"] == feature["total"]
            and feature["passed"] == 0
            and feature["skipped"] == 0
        )
        expected_reward = 0.0
    elif agent == "oracle":
        feature_pass = (
            feature["exit_code"] == 0
            and feature["passed"] == feature["total"]
            and feature["failed"] == 0
            and feature["skipped"] == 0
        )
        expected_reward = 1.0
    else:
        raise HarborValidationError(f"Unsupported Harbor agent: {agent}")

    reward_pass = abs(reward - expected_reward) <= 1e-9
    passed = (
        process_exit_code == 0
        and completed == 1
        and errored == 0
        and regression_pass
        and feature_pass
        and reward_pass
    )

    return {
        "agent": agent,
        "process_exit_code": process_exit_code,
        "completed_trials": completed,
        "errored_trials": errored,
        "reward": reward,
        "expected_reward": expected_reward,
        "regression": regression,
        "feature": feature,
        "checks": {
            "harbor_process_completed": process_exit_code == 0,
            "one_trial_completed": completed == 1,
            "no_errored_trials": errored == 0,
            "regression_suite_passed": regression_pass,
            "feature_suite_met_expectation": feature_pass,
            "reward_met_expectation": reward_pass,
        },
        "status": "PASS" if passed else "FAIL",
    }


def _run_mode(
    *,
    harbor_executable: str,
    task_root: Path,
    run_root: Path,
    agent: str,
    timeout_seconds: int,
) -> dict[str, Any]:
    run_root.mkdir(parents=True, exist_ok=False)
    command = [
        harbor_executable,
        "run",
        "-p",
        str(task_root),
        "-a",
        agent,
        "-k",
        "1",
        "-o",
        str(run_root),
        "--no-delete",
        "-y",
        "--job-name",
        f"specmill-{agent}",
    ]

    try:
        completed = subprocess.run(
            command,
            cwd=task_root.parent,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        (run_root / "harbor-process.log").write_text(
            stdout + "\n" + stderr + "\nHARBOR PROCESS TIMED OUT\n",
            encoding="utf-8",
        )
        return {
            "agent": agent,
            "status": "FAIL",
            "error": f"Harbor timed out after {timeout_seconds} seconds.",
            "process_log": str(run_root / "harbor-process.log"),
        }
    except OSError as exc:
        return {
            "agent": agent,
            "status": "FAIL",
            "error": f"Could not start Harbor: {exc}",
        }

    process_log = run_root / "harbor-process.log"
    process_log.write_text(
        (completed.stdout or "") + "\n" + (completed.stderr or ""),
        encoding="utf-8",
    )

    try:
        result_path = _find_result_file(run_root)
        result = _read_json_object(result_path, "Harbor result")
        summary_path, verifier_summary = _find_verifier_summary(run_root)
        report = _qualify_mode(
            agent=agent,
            process_exit_code=completed.returncode,
            result=result,
            verifier_summary=verifier_summary,
        )
        report.update({
            "result_file": str(result_path),
            "verifier_summary": str(summary_path),
            "process_log": str(process_log),
        })
        return report
    except HarborValidationError as exc:
        return {
            "agent": agent,
            "status": "FAIL",
            "error": str(exc),
            "process_exit_code": completed.returncode,
            "process_log": str(process_log),
        }


def validate_harbor_task(
    task_dir: str | Path,
    output_dir: str | Path,
    timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Run NOP and Oracle on one package and save a machine-readable report.

    The output directory must be new or empty so stale Harbor results cannot
    contaminate this validation run.
    """

    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or timeout_seconds <= 0:
        raise HarborValidationError("timeout_seconds must be a positive integer.")

    task_root = Path(task_dir).expanduser().resolve()
    if not task_root.is_dir() or not (task_root / "task.toml").is_file():
        raise HarborValidationError(
            f"Task directory must exist and contain task.toml: {task_root}"
        )

    output = Path(output_dir).expanduser().resolve()
    try:
        output.relative_to(task_root)
    except ValueError:
        pass
    else:
        raise HarborValidationError(
            "Validation evidence must be written outside the task package."
        )

    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise HarborValidationError(
            f"Output directory must be new or empty to prevent stale evidence: {output}"
        )

    harbor_executable = _resolve_harbor_executable()
    output.mkdir(parents=True, exist_ok=True)

    modes = {}
    for agent in ("nop", "oracle"):
        modes[agent] = _run_mode(
            harbor_executable=harbor_executable,
            task_root=task_root,
            run_root=output / agent,
            agent=agent,
            timeout_seconds=timeout_seconds,
        )

    qualified = all(modes[agent].get("status") == "PASS" for agent in ("nop", "oracle"))
    report = {
        "schema_version": "1.0",
        "task_dir": str(task_root),
        "harbor_executable": harbor_executable,
        "harbor_version_requirement": "0.25.x",
        "validation_matrix": modes,
        "status": "PASS" if qualified else "FAIL",
        "qualified": qualified,
        "qualification_rule": {
            "nop": "reward 0.0; all regression tests pass; all feature tests fail",
            "oracle": "reward 1.0; all regression tests pass; all feature tests pass",
        },
    }

    report_path = output / "validation-report.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    report["report_path"] = str(report_path)
    return report
