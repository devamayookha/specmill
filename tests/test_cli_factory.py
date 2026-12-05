import json
import sys

import specmill.cli as cli
from specmill.providers import ProviderError


def set_args(monkeypatch, output):
    monkeypatch.setattr(sys, "argv", [
        "specmill", "factory",
        "--repo", "C:/repos/click",
        "--base-commit", "a" * 40,
        "--output", str(output),
        "--target-count", "5",
        "--candidate-count", "15",
    ])


def test_factory_command_success(tmp_path, monkeypatch, capsys):
    provider = object()
    monkeypatch.setattr(
        cli.OpenAICompatibleProvider,
        "from_environment",
        classmethod(lambda cls: provider),
    )

    calls = {}

    def fake_pipeline(**kwargs):
        calls.update(kwargs)
        return {
            "status": "COMPLETED",
            "target_met": True,
            "qualified_task_count": 5,
        }

    monkeypatch.setattr(cli, "run_factory_pipeline", fake_pipeline)
    output = tmp_path / "evidence"
    set_args(monkeypatch, output)

    assert cli.main() == 0
    assert calls["provider"] is provider
    assert calls["target_count"] == 5
    assert calls["candidate_count"] == 15
    assert calls["output_dir"] == output

    report = json.loads(capsys.readouterr().out)
    assert report["qualified_task_count"] == 5


def test_factory_command_returns_failure_when_target_not_met(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        cli.OpenAICompatibleProvider,
        "from_environment",
        classmethod(lambda cls: object()),
    )
    monkeypatch.setattr(
        cli, "run_factory_pipeline",
        lambda **kwargs: {
            "status": "INCOMPLETE_TARGET_NOT_MET",
            "target_met": False,
            "qualified_task_count": 3,
        },
    )

    set_args(monkeypatch, tmp_path / "evidence")

    assert cli.main() == 1
    report = json.loads(capsys.readouterr().out)
    assert report["qualified_task_count"] == 3


def test_factory_command_reports_missing_provider_config(
    tmp_path, monkeypatch, capsys
):
    def missing_config(cls):
        raise ProviderError("SPECMILL_API_BASE_URL is not configured.")

    monkeypatch.setattr(
        cli.OpenAICompatibleProvider,
        "from_environment",
        classmethod(missing_config),
    )

    set_args(monkeypatch, tmp_path / "evidence")

    assert cli.main() == 1
    assert "SPECMILL_API_BASE_URL" in capsys.readouterr().err
