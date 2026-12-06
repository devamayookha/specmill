import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

import specmill.pipeline as pipeline


@dataclass
class FakeBaseline:
    status: str = "PASS"
    repository: str = "click"
    base_commit: str = "a" * 40
    command: list | None = None
    exit_code: int = 0
    duration_seconds: float = 1.0
    repository_clean_after: bool = True
    log_path: str = "baseline.log"
    report_path: str = "baseline.json"


class FakeAnalysis:
    def to_dict(self):
        return {
            "repository_root": "click",
            "package_root": "click/src/click",
            "package_name": "click",
            "modules": [],
            "public_api": [],
        }


class FakeInventory:
    def to_dict(self):
        return {
            "symbols": [],
            "tests": [],
            "evidence_links": [],
        }


def setup_pipeline(tmp_path, monkeypatch, baseline=None):
    repo = tmp_path / "repo"
    repo.mkdir()

    output = tmp_path / "evidence"
    candidates_file = tmp_path / "candidates.json"
    probes_file = tmp_path / "probes.json"

    candidates_file.write_text(
        json.dumps([{"id": "CLICK-001", "title": "Choice Aliases"}]),
        encoding="utf-8",
    )

    probes_file.write_text(
        json.dumps([{
            "id": "CLICK-001",
            "module": "click.types",
            "symbol": "Choice",
            "keyword": "aliases",
            "kwargs": {
                "choices": ["a"],
                "aliases": {"x": "a"},
            },
        }]),
        encoding="utf-8",
    )

    verification = SimpleNamespace(
        root=repo,
        origin_url="https://github.com/pallets/click.git",
        base_commit="a" * 40,
        head_commit="a" * 40,
        working_tree_clean=True,
    )

    state = {
        "baseline_calls": [],
        "absence_calls": [],
        "statuses": {},
    }

    monkeypatch.setattr(
        pipeline,
        "verify_repository",
        lambda **kwargs: verification,
    )

    def fake_baseline(**kwargs):
        state["baseline_calls"].append(True)
        return baseline or FakeBaseline()

    monkeypatch.setattr(pipeline, "run_baseline", fake_baseline)

    class FakeAdapter:
        def analyze(self, repository_path):
            return FakeAnalysis()

    monkeypatch.setattr(
        pipeline, "PythonRepositoryAdapter", FakeAdapter
    )

    monkeypatch.setattr(
        pipeline,
        "build_capability_inventory",
        lambda analysis: FakeInventory(),
    )

    monkeypatch.setattr(
        pipeline,
        "build_discovery_context",
        lambda **kwargs: {"schema_version": "1.0"},
    )

    def fake_evaluate(**kwargs):
        return {
            "candidates": [
                {
                    "id": candidate["id"],
                    "status": state["statuses"].get(
                        candidate["id"],
                        pipeline.READY_STATUS,
                    ),
                    "issues": [],
                }
                for candidate in kwargs["candidates"]
            ]
        }

    monkeypatch.setattr(
        pipeline, "evaluate_feature_candidates", fake_evaluate
    )

    def fake_absence(**kwargs):
        probes = kwargs["probes"]
        state["absence_calls"].append([p["id"] for p in probes])

        return {
            "results": [
                {
                    "candidate_id": probe["id"],
                    "status": "absent_at_constructor_api",
                }
                for probe in probes
            ]
        }

    monkeypatch.setattr(
        pipeline, "verify_candidate_absences", fake_absence
    )

    return repo, output, candidates_file, probes_file, state


def run_pipeline(repo, output, candidates, probes):
    return pipeline.run_candidate_pipeline(
        repository_path=repo,
        base_commit="a" * 40,
        expected_remote="https://github.com/pallets/click.git",
        output_dir=output,
        candidate_file=candidates,
        probe_file=probes,
    )


def test_successful_pipeline_writes_evidence(tmp_path, monkeypatch):
    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch
    )

    result = run_pipeline(repo, output, candidates, probes)

    assert result["status"] == "COMPLETED"
    assert result["candidate_summary"]["structurally_eligible"] == 1
    assert result["candidate_summary"]["absence_checks_run"] == 1
    assert result["candidates"][0]["constructor_api_absent"] is True
    assert result["candidates"][0]["behavioural_novelty_proven"] is False
    assert state["absence_calls"] == [["CLICK-001"]]
    assert (output / "pipeline-summary.json").is_file()


def test_failed_baseline_stops_pipeline(tmp_path, monkeypatch):
    failed = FakeBaseline(status="FAIL", exit_code=1)

    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch, baseline=failed
    )

    with pytest.raises(pipeline.PipelineError, match="Baseline did not pass"):
        run_pipeline(repo, output, candidates, probes)

    assert state["baseline_calls"]
    assert state["absence_calls"] == []
    assert not (output / "pipeline-summary.json").exists()


def test_unknown_probe_ids_are_rejected(tmp_path, monkeypatch):
    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch
    )

    probes.write_text(
        json.dumps([{"id": "CLICK-999"}]),
        encoding="utf-8",
    )

    with pytest.raises(pipeline.PipelineError, match="unknown candidates"):
        run_pipeline(repo, output, candidates, probes)

    assert state["baseline_calls"] == []
    assert state["absence_calls"] == []


def test_all_structurally_rejected_candidates_skip_absence(
    tmp_path, monkeypatch
):
    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch
    )

    state["statuses"]["CLICK-001"] = "rejected"

    result = run_pipeline(repo, output, candidates, probes)

    assert result["status"] == "BLOCKED_NO_STRUCTURALLY_VALID_CANDIDATES"
    assert result["candidate_summary"]["absence_checks_run"] == 0
    assert result["stage_gates"]["absence_verification"]["executed"] is False
    assert result["candidates"][0]["absence_status"] == (
        "not_run_structural_rejection"
    )
    assert state["absence_calls"] == []


def test_mixed_batch_verifies_only_structurally_eligible_candidates(
    tmp_path, monkeypatch
):
    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch
    )

    candidate_data = json.loads(candidates.read_text(encoding="utf-8"))
    candidate_data.append({"id": "CLICK-002", "title": "Path Extensions"})
    candidates.write_text(json.dumps(candidate_data), encoding="utf-8")

    probe_data = json.loads(probes.read_text(encoding="utf-8"))
    probe_data.append({
        "id": "CLICK-002",
        "module": "click.types",
        "symbol": "Path",
        "keyword": "allowed_extensions",
        "kwargs": {"allowed_extensions": [".txt"]},
    })
    probes.write_text(json.dumps(probe_data), encoding="utf-8")

    state["statuses"]["CLICK-002"] = "rejected"

    # A rejected candidate's probe must not be executed.
    result = run_pipeline(repo, output, candidates, probes)

    assert result["candidate_summary"]["structurally_eligible"] == 1
    assert result["candidate_summary"]["structurally_rejected"] == 1
    assert result["candidate_summary"]["absence_checks_run"] == 1
    assert state["absence_calls"] == [["CLICK-001"]]

    rejected = next(
        item for item in result["candidates"]
        if item["candidate_id"] == "CLICK-002"
    )
    assert rejected["absence_status"] == "not_run_structural_rejection"


def test_missing_probe_for_eligible_candidate_fails_closed(
    tmp_path, monkeypatch
):
    repo, output, candidates, probes, state = setup_pipeline(
        tmp_path, monkeypatch
    )

    probes.write_text("[]", encoding="utf-8")

    with pytest.raises(pipeline.PipelineError, match="no absence probes"):
        run_pipeline(repo, output, candidates, probes)

    assert state["absence_calls"] == []
