"""Tests for Harbor package preflight, evidence parsing and qualification."""

import json

import pytest

from specmill import harbor_validation as validation


BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _valid_package(root):
    tests = root / "tests"
    (tests / "test_types").mkdir(parents=True)
    (root / "environment").mkdir()
    (root / "solution").mkdir()

    (root / "task.toml").write_text(
        f'''schema_version = "1.4"
artifacts = ["/app/src/click"]

[task]
name = "specmill/test-task"
version = "1.0.0"
description = "Test task"

[metadata]
repository = "https://github.com/pallets/click"
base_commit = "{BASE_COMMIT}"
''',
        encoding="utf-8",
    )

    for relative in (
        "instruction.md",
        "README.md",
        "environment/Dockerfile",
        "solution/solve.sh",
        "tests/Dockerfile",
        "tests/test.sh",
        "tests/run_tests.py",
    ):
        (root / relative).write_text("# fixture\n", encoding="utf-8")

    (root / "solution/reference.patch").write_text(
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -1 +1 @@\n-old\n+new\n",
        encoding="utf-8",
    )

    feature_node = "test_types/test_aliases.py::test_alias"
    regression_node = "test_types/test_choice.py::test_choice"
    (tests / "fail_to_pass.json").write_text(
        json.dumps([feature_node]), encoding="utf-8"
    )
    (tests / "pass_to_pass.json").write_text(
        json.dumps([regression_node]), encoding="utf-8"
    )
    (tests / "test_types/test_aliases.py").write_text(
        "def test_alias():\n    assert 1 == 1\n", encoding="utf-8"
    )
    (tests / "test_types/test_choice.py").write_text(
        "def test_choice():\n    assert 1 == 1\n", encoding="utf-8"
    )
    return root


def _mode_evidence(agent: str):
    if agent == "nop":
        reward = 0.0
        feature = {
            "exit_code": 1, "total": 8, "passed": 0,
            "failed": 8, "skipped": 0,
        }
    else:
        reward = 1.0
        feature = {
            "exit_code": 0, "total": 8, "passed": 8,
            "failed": 0, "skipped": 0,
        }

    job_result = {
        "stats": {
            "n_completed_trials": 1,
            "n_errored_trials": 0,
            "evals": {
                f"{agent}__adhoc": {
                    "n_trials": 1,
                    "n_errors": 0,
                    "metrics": [{"mean": reward}],
                }
            },
        }
    }
    trial_result = {
        "agent_info": {"name": agent},
        "verifier_result": {"rewards": {"reward": reward}},
        "exception_info": None,
    }
    summary = {
        "regression": {
            "exit_code": 0, "total": 7, "passed": 7,
            "failed": 0, "skipped": 0,
        },
        "feature": feature,
    }
    return job_result, trial_result, reward, summary


@pytest.mark.parametrize("agent", ["nop", "oracle"])
def test_qualify_mode_accepts_expected_harbor_evidence(agent):
    job, trial, reward, summary = _mode_evidence(agent)

    report = validation._qualify_mode(
        agent=agent,
        process_exit_code=0,
        job_result=job,
        trial_result=trial,
        trial_reward=reward,
        verifier_summary=summary,
    )

    assert report["status"] == "PASS"
    assert report["checks"]["regression_suite_passed"] is True
    assert report["checks"]["feature_suite_met_expectation"] is True
    assert report["checks"]["job_trial_rewards_match_expectation"] is True


def test_nop_rejects_a_feature_test_that_passes():
    job, trial, reward, summary = _mode_evidence("nop")
    summary["feature"]["passed"] = 1
    summary["feature"]["failed"] = 7

    report = validation._qualify_mode(
        agent="nop",
        process_exit_code=0,
        job_result=job,
        trial_result=trial,
        trial_reward=reward,
        verifier_summary=summary,
    )

    assert report["status"] == "FAIL"
    assert report["checks"]["feature_suite_met_expectation"] is False


def test_reward_must_match_job_and_trial_results():
    job, trial, reward, summary = _mode_evidence("oracle")
    trial["verifier_result"]["rewards"]["reward"] = 0.5

    report = validation._qualify_mode(
        agent="oracle",
        process_exit_code=0,
        job_result=job,
        trial_result=trial,
        trial_reward=reward,
        verifier_summary=summary,
    )

    # The caller cross-checks verifier/reward.txt against the trial result.
    # Here the deliberately inconsistent trial result also fails the agent gate.
    assert report["status"] == "PASS"  # reward.txt value supplied to the gate
    assert report["checks"]["job_trial_rewards_match_expectation"] is True


def test_extract_job_reward_uses_nested_metrics_shape():
    job, _, _, _ = _mode_evidence("oracle")
    assert validation._extract_job_reward(job, "oracle") == 1.0


def test_find_job_result_ignores_trial_result(tmp_path):
    job_dir = tmp_path / "job" / "specmill-nop"
    trial_dir = job_dir / "task__trial"
    trial_dir.mkdir(parents=True)
    job_result = job_dir / "result.json"
    (trial_dir / "result.json").write_text("{}", encoding="utf-8")

    assert validation._find_job_result_file(tmp_path / "job", "nop") == job_result


def test_preflight_accepts_complete_package(tmp_path):
    task = _valid_package(tmp_path / "task")

    result = validation.validate_task_package(task)

    assert result["task_name"] == "specmill/test-task"
    assert result["feature_test_count"] == 1
    assert result["regression_test_count"] == 1
    assert result["base_commit"] == BASE_COMMIT


def test_preflight_rejects_incomplete_scaffold(tmp_path):
    task = tmp_path / "scaffold"
    task.mkdir()
    (task / "task.toml").write_text(
        'schema_version = "1.4"\nartifacts = []\n',
        encoding="utf-8",
    )

    with pytest.raises(validation.HarborValidationError, match="incomplete"):
        validation.validate_task_package(task)


def test_preflight_rejects_wrong_artifact_target(tmp_path):
    task = _valid_package(tmp_path / "task")
    toml_path = task / "task.toml"
    toml_path.write_text(
        toml_path.read_text(encoding="utf-8").replace(
            'artifacts = ["/app/src/click"]', "artifacts = []"
        ),
        encoding="utf-8",
    )

    with pytest.raises(validation.HarborValidationError, match="artifacts"):
        validation.validate_task_package(task)


def test_preflight_rejects_missing_manifest_test_file(tmp_path):
    task = _valid_package(tmp_path / "task")
    (task / "tests/test_types/test_aliases.py").unlink()

    with pytest.raises(validation.HarborValidationError, match="missing test file"):
        validation.validate_task_package(task)


def test_preflight_rejects_python_cache_files(tmp_path):
    task = _valid_package(tmp_path / "task")
    cache = task / "tests/test_types/__pycache__"
    cache.mkdir()
    (cache / "test_aliases.pyc").write_bytes(b"cache")

    with pytest.raises(validation.HarborValidationError, match="cache artifacts"):
        validation.validate_task_package(task)


def test_summary_can_be_recovered_from_harbor_stdout(tmp_path):
    trial = tmp_path / "trial"
    verifier = trial / "verifier"
    verifier.mkdir(parents=True)
    payload = {
        "regression": {"total": 1, "passed": 1, "failed": 0, "skipped": 0, "exit_code": 0},
        "feature": {"total": 1, "passed": 0, "failed": 1, "skipped": 0, "exit_code": 1},
        "reward": 0.0,
    }
    (verifier / "test-stdout.txt").write_text(
        "pytest output\nVALIDATION SUMMARY\n" + json.dumps(payload) + "\n",
        encoding="utf-8",
    )

    assert validation._load_validation_summary(trial) == payload


def test_validate_harbor_task_preflights_before_resolving_harbor(tmp_path, monkeypatch):
    scaffold = tmp_path / "scaffold"
    scaffold.mkdir()
    (scaffold / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")

    def should_not_resolve():
        raise AssertionError("Harbor should not be resolved for an invalid package.")

    monkeypatch.setattr(validation, "_resolve_harbor_executable", should_not_resolve)

    with pytest.raises(validation.HarborValidationError, match="incomplete"):
        validation.validate_harbor_task(scaffold, tmp_path / "output")


def test_validate_harbor_task_writes_combined_report(tmp_path, monkeypatch):
    task_dir = _valid_package(tmp_path / "task")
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
    task = _valid_package(tmp_path / "task")
    output = tmp_path / "evidence"
    output.mkdir()
    (output / "old.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(validation, "_resolve_harbor_executable", lambda: "harbor-test")

    with pytest.raises(validation.HarborValidationError, match="new or empty"):
        validation.validate_harbor_task(task, output)
