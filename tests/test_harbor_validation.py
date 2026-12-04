"""Tests for Harbor NOP/Oracle qualification and report handling."""

import json

import pytest

from specmill import harbor_validation as validation


def _mode_evidence(agent: str) -> tuple[dict, dict]:
    if agent == "nop":
        reward = 0.0
        feature = {
            "exit_code": 1,
            "total": 8,
            "passed": 0,
            "failed": 8,
            "skipped": 0,
        }
    else:
        reward = 1.0
        feature = {
            "exit_code": 0,
            "total": 8,
            "passed": 8,
            "failed": 0,
            "skipped": 0,
        }

    result = {
        "stats": {
            "n_completed_trials": 1,
            "n_errored_trials": 0,
            "evals": {
                f"{agent}__adhoc": {
                    "mean": reward,
                    "std": 0.0,
                }
            },
        }
    }
    summary = {
        "regression": {
            "exit_code": 0,
            "total": 7,
            "passed": 7,
            "failed": 0,
            "skipped": 0,
        },
        "feature": feature,
    }
    return result, summary


@pytest.mark.parametrize("agent", ["nop", "oracle"])
def test_qualify_mode_accepts_expected_harbor_evidence(agent):
    result, summary = _mode_evidence(agent)

    report = validation._qualify_mode(
        agent=agent,
        process_exit_code=0,
        result=result,
        verifier_summary=summary,
    )

    assert report["status"] == "PASS"
    assert report["checks"]["regression_suite_passed"] is True
    assert report["checks"]["feature_suite_met_expectation"] is True
    assert report["checks"]["reward_met_expectation"] is True


def test_nop_rejects_a_feature_test_that_passes():
    result, summary = _mode_evidence("nop")
    summary["feature"]["passed"] = 1
    summary["feature"]["failed"] = 7

    report = validation._qualify_mode(
        agent="nop",
        process_exit_code=0,
        result=result,
        verifier_summary=summary,
    )

    assert report["status"] == "FAIL"
    assert report["checks"]["feature_suite_met_expectation"] is False


def test_oracle_rejects_a_regression_failure():
    result, summary = _mode_evidence("oracle")
    summary["regression"]["failed"] = 1
    summary["regression"]["passed"] = 6

    report = validation._qualify_mode(
        agent="oracle",
        process_exit_code=0,
        result=result,
        verifier_summary=summary,
    )

    assert report["status"] == "FAIL"
    assert report["checks"]["regression_suite_passed"] is False


def test_reward_must_be_present():
    result, summary = _mode_evidence("nop")
    result["stats"]["evals"] = {}

    with pytest.raises(validation.HarborValidationError, match="numeric reward"):
        validation._qualify_mode(
            agent="nop",
            process_exit_code=0,
            result=result,
            verifier_summary=summary,
        )


def test_suite_counts_must_be_consistent():
    _, summary = _mode_evidence("oracle")
    summary["feature"]["passed"] = 7

    with pytest.raises(validation.HarborValidationError, match="do not add up"):
        validation._suite_counts(summary, "feature")


def test_validate_harbor_task_writes_combined_report(tmp_path, monkeypatch):
    task_dir = tmp_path / "task"
    task_dir.mkdir()
    (task_dir / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")

    calls = []

    def fake_run_mode(**kwargs):
        agent = kwargs["agent"]
        calls.append(agent)
        return {
            "agent": agent,
            "status": "PASS",
            "reward": 0.0 if agent == "nop" else 1.0,
        }

    monkeypatch.setattr(validation, "_resolve_harbor_executable", lambda: "harbor-test")
    monkeypatch.setattr(validation, "_run_mode", fake_run_mode)

    output = tmp_path / "evidence"
    report = validation.validate_harbor_task(task_dir, output)

    assert calls == ["nop", "oracle"]
    assert report["status"] == "PASS"
    assert report["qualified"] is True
    saved = json.loads((output / "validation-report.json").read_text(encoding="utf-8"))
    assert saved["qualified"] is True


def test_validate_rejects_nonempty_output_directory(tmp_path, monkeypatch):
    task_dir = tmp_path / "task"
    task_dir.mkdir()
    (task_dir / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
    output = tmp_path / "evidence"
    output.mkdir()
    (output / "old.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(validation, "_resolve_harbor_executable", lambda: "harbor-test")

    with pytest.raises(validation.HarborValidationError, match="new or empty"):
        validation.validate_harbor_task(task_dir, output)
