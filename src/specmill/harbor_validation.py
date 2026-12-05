"""Preflight and execute Harbor NOP/Oracle validation for Click task packages."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any


class HarborValidationError(RuntimeError):
    """Raised when a task package or Harbor validation evidence is invalid."""


_REQUIRED_FILES = (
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
_CLICK_REPOSITORY_URLS = {
    "https://github.com/pallets/click",
    "https://github.com/pallets/click.git",
}


def _resolve_harbor_executable() -> str:
    """Find Harbor in the active Python environment before consulting PATH."""

    scripts_dir = Path(sysconfig.get_path("scripts"))
    names = ("harbor.exe", "harbor") if os.name == "nt" else ("harbor",)
    candidates = [scripts_dir / name for name in names]
    candidates.extend(Path(sys.executable).resolve().parent / name for name in names)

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


def _read_manifest(path: Path, label: str) -> list[str]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HarborValidationError(f"Cannot read {label}: {exc}") from exc

    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item.strip() for item in value)
    ):
        raise HarborValidationError(f"{label} must be a non-empty JSON list of test node IDs.")
    if len(value) != len(set(value)):
        raise HarborValidationError(f"{label} contains duplicate test node IDs.")
    return value


def _toml_string(text: str, key: str) -> str:
    match = re.search(rf'(?m)^{re.escape(key)}\s*=\s*"([^"]*)"\s*$', text)
    if not match:
        raise HarborValidationError(f"task.toml is missing a valid {key!r} string.")
    return match.group(1)


def validate_task_package(task_dir: str | Path) -> dict[str, Any]:
    """Reject incomplete scaffolds before spending time or compute on Harbor."""

    root = Path(task_dir).expanduser().resolve()
    if not root.is_dir():
        raise HarborValidationError(f"Task directory does not exist: {root}")

    missing = [relative for relative in _REQUIRED_FILES if not (root / relative).is_file()]
    if missing:
        raise HarborValidationError(
            "Task package is incomplete; missing required files: " + ", ".join(missing)
        )

    task_text = (root / "task.toml").read_text(encoding="utf-8-sig")
    repository = _toml_string(task_text, "repository")
    base_commit = _toml_string(task_text, "base_commit")
    task_name = _toml_string(task_text, "name")

    if repository not in _CLICK_REPOSITORY_URLS:
        raise HarborValidationError(
            f"Task metadata does not identify the approved Click repository: {repository}"
        )
    if not re.fullmatch(r"[0-9a-fA-F]{40}", base_commit):
        raise HarborValidationError("task.toml must contain the full 40-character base_commit.")
    if not task_name.startswith("specmill/"):
        raise HarborValidationError("task.toml task.name must use the specmill/ namespace.")

    artifacts_match = re.search(r"(?m)^artifacts\s*=\s*(\[[^\]]*\])\s*$", task_text)
    if not artifacts_match:
        raise HarborValidationError("task.toml is missing its Click artifacts list.")
    try:
        artifacts = json.loads(artifacts_match.group(1))
    except json.JSONDecodeError as exc:
        raise HarborValidationError("task.toml artifacts must be a valid string array.") from exc
    if artifacts != ["/app/src/click"]:
        raise HarborValidationError(
            "Task artifacts must target the Click source tree at /app/src/click."
        )

    patch = (root / "solution/reference.patch").read_text(encoding="utf-8-sig")
    if "diff --git " not in patch:
        raise HarborValidationError("solution/reference.patch does not contain a Git diff.")

    feature_ids = _read_manifest(root / "tests/fail_to_pass.json", "fail_to_pass.json")
    regression_ids = _read_manifest(root / "tests/pass_to_pass.json", "pass_to_pass.json")
    overlap = set(feature_ids) & set(regression_ids)
    if overlap:
        raise HarborValidationError(
            "Feature and regression manifests overlap: " + ", ".join(sorted(overlap))
        )

    tests_root = (root / "tests").resolve()
    for label, node_ids in (
        ("fail_to_pass.json", feature_ids),
        ("pass_to_pass.json", regression_ids),
    ):
        for node_id in node_ids:
            if "::" not in node_id:
                raise HarborValidationError(f"Invalid test node ID in {label}: {node_id!r}")
            relative, test_name = node_id.split("::", 1)
            test_path = (tests_root / relative).resolve()
            if not test_path.is_relative_to(tests_root):
                raise HarborValidationError(f"Test node ID escapes the tests directory: {node_id}")
            if not test_path.is_file():
                raise HarborValidationError(
                    f"Test node ID references missing test file in {label}: {node_id}"
                )
            if not test_name.strip():
                raise HarborValidationError(f"Test node ID has an empty test name: {node_id}")

    cache_files = [
        path for path in (root / "tests").rglob("*")
        if path.is_dir() and path.name == "__pycache__"
        or path.is_file() and path.suffix == ".pyc"
    ]
    if cache_files:
        raise HarborValidationError(
            "Task package contains Python cache artifacts: "
            + ", ".join(str(path.relative_to(root)) for path in cache_files)
        )

    return {
        "task_name": task_name,
        "repository": repository,
        "base_commit": base_commit,
        "feature_test_count": len(feature_ids),
        "regression_test_count": len(regression_ids),
        "feature_node_ids": feature_ids,
        "regression_node_ids": regression_ids,
    }


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _extract_job_reward(result: dict[str, Any], agent: str) -> float:
    """Extract reward from Harbor's job-level stats.evals[agent].metrics."""

    stats = result.get("stats")
    evals = stats.get("evals") if isinstance(stats, dict) else None
    if not isinstance(evals, dict):
        raise HarborValidationError("Harbor job result is missing stats.evals.")

    eval_record = evals.get(f"{agent}__adhoc")
    if not isinstance(eval_record, dict):
        raise HarborValidationError(
            f"Harbor job result is missing the {agent}__adhoc evaluation record."
        )

    errors = eval_record.get("n_errors")
    if isinstance(errors, bool) or not isinstance(errors, int):
        raise HarborValidationError("Harbor evaluation record has no valid n_errors count.")
    if errors != 0:
        raise HarborValidationError(f"Harbor reported {errors} evaluation errors for {agent}.")

    metrics = eval_record.get("metrics")
    if not isinstance(metrics, list) or len(metrics) != 1 or not isinstance(metrics[0], dict):
        raise HarborValidationError("Harbor evaluation record must contain one aggregate metric.")

    reward = _numeric(metrics[0].get("mean"))
    if reward is None:
        raise HarborValidationError("Harbor aggregate reward metric is not numeric.")
    return reward


def _find_job_result_file(run_root: Path, agent: str) -> Path:
    """Select the job result, not the similarly named per-trial result."""

    expected_parent = f"specmill-{agent}"
    matches = sorted(
        path for path in run_root.rglob("result.json")
        if path.parent.name == expected_parent
    )
    if len(matches) != 1:
        raise HarborValidationError(
            f"Expected exactly one job-level result.json in {expected_parent}; "
            f"found {len(matches)} under {run_root}."
        )
    return matches[0]


def _find_trial_result_file(job_result_path: Path) -> Path:
    trial_results = sorted(
        path for path in job_result_path.parent.rglob("result.json")
        if path != job_result_path
    )
    if len(trial_results) != 1:
        raise HarborValidationError(
            f"Expected exactly one trial result.json for -k 1; found {len(trial_results)}."
        )
    return trial_results[0]


def _load_validation_summary(trial_dir: Path) -> dict[str, Any]:
    """Read the task runner's summary file or its JSON summary printed to stdout."""

    verifier_dir = trial_dir / "verifier"
    summary_path = verifier_dir / "summary.json"
    if summary_path.is_file():
        return _read_json_object(summary_path, "task verifier summary")

    stdout_path = verifier_dir / "test-stdout.txt"
    if not stdout_path.is_file():
        raise HarborValidationError(
            f"Verifier evidence is missing both summary.json and test-stdout.txt in {verifier_dir}."
        )

    output = stdout_path.read_text(encoding="utf-8-sig")
    marker = "VALIDATION SUMMARY"
    marker_index = output.rfind(marker)
    if marker_index < 0:
        raise HarborValidationError(
            "Verifier stdout does not contain the task runner's VALIDATION SUMMARY block."
        )

    payload = output[marker_index + len(marker):].lstrip(" :\r\n")
    try:
        summary, _ = json.JSONDecoder().raw_decode(payload)
    except json.JSONDecodeError as exc:
        raise HarborValidationError(
            f"Could not parse the verifier summary from test-stdout.txt: {exc}"
        ) from exc

    if not isinstance(summary, dict):
        raise HarborValidationError("Task verifier summary must be a JSON object.")
    return summary


def _read_trial_reward(trial_dir: Path, trial_result: dict[str, Any]) -> float:
    """Cross-check the trial result reward against verifier/reward.txt."""

    verifier_result = trial_result.get("verifier_result")
    rewards = verifier_result.get("rewards") if isinstance(verifier_result, dict) else None
    trial_reward = _numeric(rewards.get("reward")) if isinstance(rewards, dict) else None
    if trial_reward is None:
        raise HarborValidationError("Trial result is missing verifier_result.rewards.reward.")

    reward_path = trial_dir / "verifier" / "reward.txt"
    if not reward_path.is_file():
        raise HarborValidationError(f"Trial verifier is missing reward.txt: {reward_path}")
    try:
        file_reward = float(reward_path.read_text(encoding="utf-8-sig").strip())
    except (OSError, ValueError) as exc:
        raise HarborValidationError(f"Could not parse verifier reward.txt: {exc}") from exc

    if abs(trial_reward - file_reward) > 1e-9:
        raise HarborValidationError(
            f"Trial result reward {trial_reward} disagrees with reward.txt {file_reward}."
        )

    if trial_result.get("exception_info") is not None:
        raise HarborValidationError("Harbor trial contains exception_info.")
    return trial_reward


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
        raise HarborValidationError(f"The {suite} suite counts do not add up to its total.")
    return result


def _qualify_mode(
    *,
    agent: str,
    process_exit_code: int,
    job_result: dict[str, Any],
    trial_result: dict[str, Any],
    trial_reward: float,
    verifier_summary: dict[str, Any],
    expected_feature_count: int,
    expected_regression_count: int,
) -> dict[str, Any]:
    stats = job_result.get("stats")
    completed = stats.get("n_completed_trials") if isinstance(stats, dict) else None
    errored = stats.get("n_errored_trials") if isinstance(stats, dict) else None
    if (
        isinstance(completed, bool) or not isinstance(completed, int)
        or isinstance(errored, bool) or not isinstance(errored, int)
    ):
        raise HarborValidationError(
            "Harbor job result is missing valid completed/errored trial counts."
        )

    job_reward = _extract_job_reward(job_result, agent)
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

    reward_consistent = (
        abs(job_reward - trial_reward) <= 1e-9
        and abs(trial_reward - expected_reward) <= 1e-9
    )
    manifest_counts_match = (
        feature["total"] == expected_feature_count
        and regression["total"] == expected_regression_count
    )
    passed = (
        process_exit_code == 0
        and completed == 1
        and errored == 0
        and regression_pass
        and feature_pass
        and reward_consistent
        and manifest_counts_match
    )

    agent_info = trial_result.get("agent_info")
    actual_agent = agent_info.get("name") if isinstance(agent_info, dict) else None
    if actual_agent != agent:
        passed = False

    return {
        "agent": agent,
        "process_exit_code": process_exit_code,
        "completed_trials": completed,
        "errored_trials": errored,
        "job_reward": job_reward,
        "trial_reward": trial_reward,
        "expected_reward": expected_reward,
        "regression": regression,
        "feature": feature,
        "checks": {
            "harbor_process_completed": process_exit_code == 0,
            "one_trial_completed": completed == 1,
            "no_errored_trials": errored == 0,
            "regression_suite_passed": regression_pass,
            "feature_suite_met_expectation": feature_pass,
            "job_trial_rewards_match_expectation": reward_consistent,
            "test_counts_match_manifests": manifest_counts_match,
            "agent_identity_matches": actual_agent == agent,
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
    expected_feature_count: int,
    expected_regression_count: int,
) -> dict[str, Any]:
    run_root.mkdir(parents=True, exist_ok=False)
    command = [
        harbor_executable, "run", "-p", str(task_root),
        "-a", agent, "-k", "1", "-o", str(run_root),
        "--no-delete", "-y", "--job-name", f"specmill-{agent}",
    ]

    try:
        completed = subprocess.run(
            command, cwd=task_root.parent, capture_output=True,
            text=True, timeout=timeout_seconds, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        log = run_root / "harbor-process.log"
        log.write_text(stdout + "\n" + stderr + "\nHARBOR PROCESS TIMED OUT\n", encoding="utf-8")
        return {"agent": agent, "status": "FAIL", "error": f"Harbor timed out after {timeout_seconds} seconds.", "process_log": str(log)}
    except OSError as exc:
        return {"agent": agent, "status": "FAIL", "error": f"Could not start Harbor: {exc}"}

    process_log = run_root / "harbor-process.log"
    process_log.write_text((completed.stdout or "") + "\n" + (completed.stderr or ""), encoding="utf-8")

    try:
        job_path = _find_job_result_file(run_root, agent)
        trial_path = _find_trial_result_file(job_path)
        job_result = _read_json_object(job_path, "Harbor job result")
        trial_result = _read_json_object(trial_path, "Harbor trial result")
        summary = _load_validation_summary(trial_path.parent)
        trial_reward = _read_trial_reward(trial_path.parent, trial_result)
        report = _qualify_mode(
            agent=agent,
            process_exit_code=completed.returncode,
            job_result=job_result,
            trial_result=trial_result,
            trial_reward=trial_reward,
            verifier_summary=summary,
            expected_feature_count=expected_feature_count,
            expected_regression_count=expected_regression_count,
        )
        report.update({
            "job_result_file": str(job_path),
            "trial_result_file": str(trial_path),
            "verifier_directory": str(trial_path.parent / "verifier"),
            "process_log": str(process_log),
        })
        return report
    except HarborValidationError as exc:
        return {
            "agent": agent, "status": "FAIL", "error": str(exc),
            "process_exit_code": completed.returncode, "process_log": str(process_log),
        }


def validate_harbor_task(
    task_dir: str | Path,
    output_dir: str | Path,
    timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Preflight a package, run Harbor NOP and Oracle, and save qualification evidence."""

    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or timeout_seconds <= 0:
        raise HarborValidationError("timeout_seconds must be a positive integer.")

    package = validate_task_package(task_dir)
    task_root = Path(task_dir).expanduser().resolve()
    output = Path(output_dir).expanduser().resolve()
    try:
        output.relative_to(task_root)
    except ValueError:
        pass
    else:
        raise HarborValidationError("Validation evidence must be written outside the task package.")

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
            expected_feature_count=package["feature_test_count"],
            expected_regression_count=package["regression_test_count"],
        )

    qualified = all(modes[agent].get("status") == "PASS" for agent in ("nop", "oracle"))
    report = {
        "schema_version": "1.1",
        "task_dir": str(task_root),
        "task_package": package,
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
    report["report_path"] = str(report_path)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report
