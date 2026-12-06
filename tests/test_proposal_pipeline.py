import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from specmill.pipeline import (
    PipelineError,
    run_proposal_pipeline,
)
from specmill.proposal_generation import FeatureProposalError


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
            "test_files": [],
        }


class FakeInventory:
    def to_dict(self):
        return {
            "package_name": "click",
            "symbols": [],
            "tests": [],
            "evidence_links": [],
            "summary": {},
        }


class FakeProvider:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def generate(self, prompt):
        self.calls += 1
        return self.response

def make_candidate():
    return {
        "title": "Choice Input Aliases",
        "description": "Allow alternative input tokens to resolve to canonical Choice values.",
        "user_benefit": "Makes command-line interfaces easier to use.",
        "change_type": "feature",
        "affected_modules": ["click/types.py"],
        "related_symbols": ["click.types.Choice"],
        "acceptance_criteria": [
            "A configured alias resolves to its canonical choice.",
            "Canonical choices continue working.",
            "Invalid aliases are rejected.",
        ],
        "test_scenarios": [
            "Resolve an alternative input token.",
            "Resolve a canonical choice.",
            "Reject an invalid alias target.",
        ],
        "behaviour_signature": "choice-aliases-resolve-to-canonical-values",
        "absence_probes": [
            {
                "module": "click.types",
                "symbol": "Choice",
                "keyword": "aliases",
                "kwargs": {
                    "choices": ["one", "two"],
                    "aliases": {"first": "one"},
                },
            }
        ],
    }

def setup_pipeline(tmp_path, monkeypatch, baseline=None):
    repo = tmp_path / "repo"
    repo.mkdir()

    output = tmp_path / "evidence"

    verification = SimpleNamespace(
        root=repo,
        origin_url="https://github.com/pallets/click.git",
        base_commit="a" * 40,
        head_commit="a" * 40,
        working_tree_clean=True,
    )

    monkeypatch.setattr(
        "specmill.pipeline.verify_repository",
        lambda **kwargs: verification,
    )

    monkeypatch.setattr(
        "specmill.pipeline.run_baseline",
        lambda **kwargs: baseline or FakeBaseline(),
    )

    class FakeAdapter:
        def analyze(self, repository_path):
            return FakeAnalysis()

    monkeypatch.setattr(
        "specmill.pipeline.PythonRepositoryAdapter",
        FakeAdapter,
    )

    monkeypatch.setattr(
        "specmill.pipeline.build_capability_inventory",
        lambda analysis: FakeInventory(),
    )

    discovery_context = {
        "schema_version": "1.0",
        "repository": {"name": "click"},
        "package": {"name": "click"},
        "modules": [
            {
                "path": "click/types.py",
                "module": "click.types",
                "classes": ["Choice"],
                "functions": [],
            }
        ],
        "symbols": [
            {
                "qualified_name": "click.types.Choice",
                "name": "Choice",
                "kind": "class",
                "exported": True,
                "visibility": "public",
            }
        ],
        "symbol_reference_index": ["click.types.Choice"],
        "tests": {"items": []},
        "evidence_summary": {"coverage_claim": False},
    }

    monkeypatch.setattr(
        "specmill.pipeline.build_discovery_context",
        lambda **kwargs: discovery_context,
    )

    return repo, output


def run_pipeline(repo, output, provider):
    return run_proposal_pipeline(
        repository_path=repo,
        base_commit="a" * 40,
        expected_remote="https://github.com/pallets/click.git",
        output_dir=output,
        provider=provider,
        candidate_count=1,
    )


def test_autonomous_pipeline_generates_and_evaluates_proposals(
    tmp_path, monkeypatch
):
    repo, output = setup_pipeline(tmp_path, monkeypatch)

    provider = FakeProvider(
        json.dumps({"candidates": [make_candidate()]})
    )

    result = run_pipeline(repo, output, provider)

    assert provider.calls == 1
    assert result["pipeline"] == "autonomous_feature_proposal_generation"
    assert result["candidate_summary"]["generated"] == 1
    assert result["candidate_summary"]["structurally_qualified"] == 1
    assert result["candidate_summary"]["task_packages_generated"] == 0

    assert (output / "generated-proposals.json").is_file()
    assert (output / "candidate-evaluation.json").is_file()
    assert (output / "pipeline-summary.json").is_file()


def test_failed_baseline_prevents_proposal_generation(
    tmp_path, monkeypatch
):
    failed = FakeBaseline(
        status="FAIL",
        exit_code=1,
        repository_clean_after=True,
    )

    repo, output = setup_pipeline(tmp_path, monkeypatch, baseline=failed)

    provider = FakeProvider(
        json.dumps({"candidates": [make_candidate()]})
    )

    with pytest.raises(PipelineError, match="Baseline did not pass"):
        run_pipeline(repo, output, provider)

    assert provider.calls == 0
    assert not (output / "generated-proposals.json").exists()


def test_invalid_provider_response_is_rejected(
    tmp_path, monkeypatch
):
    repo, output = setup_pipeline(tmp_path, monkeypatch)

    provider = FakeProvider("This is not valid JSON.")

    with pytest.raises(FeatureProposalError, match="valid JSON"):
        run_pipeline(repo, output, provider)

    assert provider.calls == 1
    assert (output / "discovery-context.json").is_file()
    assert not (output / "pipeline-summary.json").exists()
