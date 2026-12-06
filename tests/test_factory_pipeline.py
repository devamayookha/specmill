import json
from pathlib import Path

import pytest
from types import SimpleNamespace

import specmill.factory_pipeline as factory
from specmill.task_generation import GeneratedImplementation
from specmill.task_validation import SuiteResult


BASE_COMMIT = "a" * 40
CLICK_REMOTE = "https://github.com/pallets/click.git"

PATCH = """diff --git a/src/demo/core.py b/src/demo/core.py
index 1111111..2222222 100644
--- a/src/demo/core.py
+++ b/src/demo/core.py
@@ -1 +1,2 @@
-class Widget:
+class Widget:
+    pass
"""


def make_candidate(candidate_id, title, signature):
    return {
        "id": candidate_id,
        "title": title,
        "description": f"Add {title.lower()} behaviour.",
        "user_benefit": f"Users gain {title.lower()} functionality.",
        "change_type": "feature",
        "affected_modules": ["demo/core.py"],
        "related_symbols": ["demo.core.Widget"],
        "acceptance_criteria": [
            "New behaviour is available.",
            "Existing behaviour remains compatible.",
            "Invalid input is handled safely.",
        ],
        "test_scenarios": [
            "Verify primary behaviour.",
            "Verify invalid input.",
            "Verify backward compatibility.",
        ],
        "behaviour_signature": signature,
        "absence_probes": [
            {
                "id": f"{candidate_id}-P001",
                "module": "demo.core",
                "symbol": "Widget",
                "keyword": "new_option",
                "kwargs": {"new_option": True},
            }
        ],
    }


class FakeProvider:
    provider_name = "integration-test"
    model_name = "fake-model"

    def generate(self, prompt):
        return json.dumps({
            "decisions": [
                {
                    "candidate_id": "AUTO-001",
                    "status": "distinct",
                    "overlaps_with": [],
                    "reason": "Different observable behaviour.",
                },
                {
                    "candidate_id": "AUTO-002",
                    "status": "distinct",
                    "overlaps_with": [],
                    "reason": "Separate user-facing capability.",
                },
            ]
        })


class FakeAnalysis:
    def __init__(self, repository):
        self.repository = repository

    def to_dict(self):
        return {
            "repository_root": str(self.repository),
            "package_root": str(self.repository / "src" / "demo"),
            "package_name": "demo",
            "modules": [{
                "path": "demo/core.py",
                "module": "demo.core",
                "classes": ["Widget"],
                "functions": [],
            }],
            "public_api": [],
            "lazy_public_api": [],
            "test_files": ["tests/test_existing.py"],
            "test_configuration": {},
        }


class FakeInventory:
    def to_dict(self):
        return {
            "symbols": [],
            "tests": [],
            "evidence_links": [],
            "summary": {},
        }


def make_validation():
    feature_path = "specmill_generated/auto-001/test_feature.py"
    feature_content = """def test_feature_one():
    assert True

def test_feature_two():
    assert True

def test_feature_three():
    assert True
"""

    def suite(exit_code, passed, failed, label):
        return SuiteResult(
            exit_code=exit_code,
            total=passed + failed,
            passed=passed,
            failed=failed,
            errors=0,
            skipped=0,
            log_path=f"{label}.log",
        )

    result = SimpleNamespace(
        feature_tests={feature_path: feature_content},
        feature_node_ids=(
            f"tests/{feature_path}::test_feature_one",
            f"tests/{feature_path}::test_feature_two",
            f"tests/{feature_path}::test_feature_three",
        ),
        nop_regression=suite(0, 1, 0, "nop-regression"),
        nop_feature=suite(1, 0, 3, "nop-feature"),
        oracle_regression=suite(0, 1, 0, "oracle-regression"),
        oracle_feature=suite(0, 3, 0, "oracle-feature"),
        changed_source_files=("src/demo/core.py",),
    )

    result.to_dict = lambda: {
        "feature_test_count": 3,
        "feature_node_ids": list(result.feature_node_ids),
        "nop_qualified": True,
        "oracle_qualified": True,
        "changed_source_files": ["src/demo/core.py"],
    }
    return result


def test_factory_runs_candidate_through_package_qualification(
    tmp_path,
    monkeypatch,
):
    repository = tmp_path / "click"
    source_file = repository / "src" / "demo" / "core.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_text(
        "class Widget:\n    pass\n",
        encoding="utf-8",
    )
    (repository / "src" / "demo" / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )

    output = tmp_path / "factory-output"

    verification = SimpleNamespace(
        root=repository,
        origin_url=CLICK_REMOTE,
        base_commit=BASE_COMMIT,
        head_commit=BASE_COMMIT,
        working_tree_clean=True,
    )

    baseline = SimpleNamespace(
        status="PASS",
        repository=str(repository),
        base_commit=BASE_COMMIT,
        command=["pytest"],
        exit_code=0,
        duration_seconds=1.0,
        repository_clean_after=True,
        log_path="baseline.log",
        report_path="baseline.json",
    )

    candidates = [
        make_candidate("AUTO-001", "Feature One", "feature-one"),
        make_candidate("AUTO-002", "Feature Two", "feature-two"),
    ]

    absence_calls = []

    def fake_absence_verification(repository_root, probes, timeout_seconds):
        absence_calls.append((Path(repository_root), probes))
        return {
            "schema_version": "1.0",
            "verification_method": "isolated_runtime_constructor_probe",
            "repository_root": str(repository_root),
            "summary": {
                "total_probes": len(probes),
                "absent_at_constructor_api": len(probes),
                "keyword_accepted": 0,
                "inconclusive": 0,
                "other_results": 0,
            },
            "behavioural_novelty_claim": False,
            "results": [
                {
                    "candidate_id": probe["id"],
                    "status": "absent_at_constructor_api",
                    "module": probe["module"],
                    "symbol": probe["symbol"],
                    "keyword": probe["keyword"],
                    "return_code": 0,
                    "scope": "constructor_api_only",
                    "behavioural_novelty_proven": False,
                }
                for probe in probes
            ],
        }

    monkeypatch.setattr(
        factory, "verify_candidate_absences", fake_absence_verification
    )

    monkeypatch.setattr(factory, "verify_repository",
                        lambda **kwargs: verification)
    monkeypatch.setattr(factory, "run_baseline",
                        lambda **kwargs: baseline)

    class Adapter:
        def analyze(self, repository_path):
            return FakeAnalysis(repository_path)

    monkeypatch.setattr(factory, "PythonRepositoryAdapter", Adapter)
    monkeypatch.setattr(factory, "build_capability_inventory",
                        lambda analysis: FakeInventory())
    monkeypatch.setattr(factory, "build_discovery_context",
                        lambda **kwargs: {
                            "schema_version": "1.0",
                            "modules": [],
                            "symbols": [],
                        })
    monkeypatch.setattr(factory, "generate_feature_proposals",
                        lambda **kwargs: candidates)
    monkeypatch.setattr(
        factory,
        "evaluate_feature_candidates",
        lambda proposals, discovery: {
            "candidates": [
                {
                    "id": item["id"],
                    "status": "ready_for_absence_verification",
                    "issues": [],
                }
                for item in proposals
            ]
        },
    )

    monkeypatch.setattr(
        factory,
        "select_regression_tests",
        lambda **kwargs: {
            "node_ids": ["tests/test_existing.py::test_existing"],
            "regression_tests": {
                "test_existing.py": (
                    "def test_existing():\n"
                    "    assert True\n"
                ),
            },
            "support_files": {},
            "selected_tests": [],
            "selection_method": "integration-test",
            "coverage_claim": False,
        },
    )

    def fake_generate_implementation(provider, candidate, source_context):
        assert candidate["affected_modules"] == ["src/demo/core.py"]
        assert "src/demo/core.py" in source_context

        return GeneratedImplementation(
            reference_patch=PATCH,
            feature_tests={
                "test_feature.py": (
                    "def test_feature_one():\n"
                    "    assert True\n"
                    "def test_feature_two():\n"
                    "    assert True\n"
                    "def test_feature_three():\n"
                    "    assert True\n"
                )
            },
            feature_node_ids=(
                "test_feature.py::test_feature_one",
                "test_feature.py::test_feature_two",
                "test_feature.py::test_feature_three",
            ),
            implementation_summary="Integration-test implementation.",
        )

    monkeypatch.setattr(factory, "generate_implementation",
                        fake_generate_implementation)
    monkeypatch.setattr(factory, "validate_generated_implementation",
                        lambda **kwargs: make_validation())

    harbor_calls = []

    def fake_harbor_validation(task_dir, output_dir, timeout_seconds):
        assert Path(task_dir).is_dir()
        harbor_calls.append(Path(task_dir))
        return {
            "status": "PASS",
            "qualified": True,
            "validation_matrix": {
                "nop": {"status": "PASS"},
                "oracle": {"status": "PASS"},
            },
        }

    monkeypatch.setattr(factory, "validate_harbor_task",
                        fake_harbor_validation)

    result = factory.run_factory_pipeline(
        repository_path=repository,
        base_commit=BASE_COMMIT,
        expected_remote=CLICK_REMOTE,
        output_dir=output,
        provider=FakeProvider(),
        target_count=1,
        candidate_count=2,
    )

    assert result["status"] == "COMPLETED"
    assert result["target_met"] is True
    assert result["qualified_task_count"] == 1
    assert result["candidate_results"][0]["status"] == "QUALIFIED"
    assert len(harbor_calls) == 1
    assert len(absence_calls) == 2
    assert (output / "candidate-evidence" / "AUTO-001-absence-verification.json").is_file()
    assert result["candidate_results"][0]["constructor_api_absence_verified"] is True
    assert result["candidate_results"][0]["behavioural_novelty_proven"] is False

    package = Path(result["qualified_tasks"][0]["task_package"])

    assert (package / "task.toml").is_file()
    assert (package / "instruction.md").is_file()
    assert (package / "solution" / "reference.patch").is_file()
    assert (package / "tests" / "fail_to_pass.json").is_file()
    assert (package / "tests" / "pass_to_pass.json").is_file()

    summary_path = output / "pipeline-summary.json"
    assert summary_path.is_file()

    saved = json.loads(summary_path.read_text(encoding="utf-8"))
    assert saved["qualified_task_count"] == 1
    assert saved["target_met"] is True

    assert (output / "distinctness-review.json").is_file()
    assert (output / "generation-records" / "distinctness.json").is_file()
    assert (output / "candidate-results.json").is_file()
    assert (output / "qualified-tasks.json").is_file()

def make_absence_probe(probe_id="AUTO-001-P001"):
    return {
        "id": probe_id,
        "probe_type": "constructor_keyword",
        "module": "demo.core",
        "symbol": "Widget",
        "keyword": "new_option",
        "kwargs": {"new_option": True},
    }


def make_absence_result(probe=None):
    probe = probe or make_absence_probe()
    return {
        "candidate_id": probe["id"],
        "probe_type": probe.get("probe_type", "constructor_keyword"),
        "status": "absent_at_constructor_api",
        "module": probe["module"],
        "symbol": probe["symbol"],
        "keyword": probe["keyword"],
        "return_code": 0,
        "scope": "constructor_api_only",
        "behavioural_novelty_proven": False,
    }


def make_typed_absence_result(probe):
    probe_type = probe["probe_type"]
    result = {
        "candidate_id": probe["id"],
        "probe_type": probe_type,
        "module": probe["module"],
        "symbol": probe["symbol"],
        "return_code": 0,
        "behavioural_novelty_proven": False,
    }
    if probe_type == "method_signature_parameter":
        result.update({
            "method": probe["method"],
            "parameter": probe["parameter"],
            "status": "absent_parameter",
            "scope": "method_signature_only",
        })
    elif probe_type == "callable_signature_parameter":
        result.update({
            "parameter": probe["parameter"],
            "status": "absent_parameter",
            "scope": "callable_signature_only",
        })
    elif probe_type == "format_template_token":
        result.update({
            "probe_key": probe["probe_key"],
            "method": probe["method"],
            "template": probe["template"],
            "status": "absent_template_token",
            "scope": "allowlisted_formatter_token",
        })
    else:
        result.update({
            "keyword": probe["keyword"],
            "status": "absent_at_constructor_api",
            "scope": "constructor_api_only",
        })
    return result


def make_absence_report(probes=None, results=None):
    probes = probes or [make_absence_probe()]
    results = (
        results
        if results is not None
        else [make_absence_result(probe) for probe in probes]
    )
    statuses = [item.get("status") for item in results]
    return {
        "schema_version": "1.1",
        "verification_method": "allowlisted_isolated_runtime_probes",
        "summary": {
            "total_probes": len(results),
            "absent_at_constructor_api": statuses.count("absent_at_constructor_api"),
            "keyword_accepted": statuses.count("keyword_accepted"),
            "absent_parameter": statuses.count("absent_parameter"),
            "parameter_present": statuses.count("parameter_present"),
            "absent_template_token": statuses.count("absent_template_token"),
            "template_token_present": statuses.count("template_token_present"),
            "inconclusive": sum(
                status in {"inconclusive", "inconclusive_variadic_kwargs"}
                for status in statuses
            ),
            "other_results": sum(
                status not in {
                    "absent_at_constructor_api",
                    "keyword_accepted",
                    "absent_parameter",
                    "parameter_present",
                    "absent_template_token",
                    "template_token_present",
                    "inconclusive",
                    "inconclusive_variadic_kwargs",
                }
                for status in statuses
            ),
        },
        "behavioural_novelty_claim": False,
        "results": results,
    }


def test_absence_report_accepts_complete_matching_absence_evidence():
    probes = [make_absence_probe(), make_absence_probe("AUTO-001-P002")]
    report = make_absence_report(probes)

    assert factory._absence_report_passes(report, probes) is True


def test_absence_report_accepts_method_callable_and_formatter_absence():
    probes = [
        {
            "id": "MIXED-P001",
            "probe_type": "method_signature_parameter",
            "module": "click.core",
            "symbol": "Group",
            "method": "add_command",
            "parameter": "aliases",
        },
        {
            "id": "MIXED-P002",
            "probe_type": "callable_signature_parameter",
            "module": "click.termui",
            "symbol": "prompt",
            "parameter": "max_attempts",
        },
        {
            "id": "MIXED-P003",
            "probe_type": "format_template_token",
            "probe_key": "click_progress_bar_rate",
            "module": "click._termui_impl",
            "symbol": "ProgressBar",
            "method": "format_progress_line",
            "template": "%(label)s %(rate)s",
        },
    ]
    report = make_absence_report(
        probes,
        [make_typed_absence_result(probe) for probe in probes],
    )

    assert factory._absence_report_passes(report, probes) is True


@pytest.mark.parametrize(
    "probe_status",
    [
        "keyword_accepted",
        "parameter_present",
        "template_token_present",
        "inconclusive",
        "inconclusive_variadic_kwargs",
        "timeout",
        "error",
        "wrong_source",
    ],
)
def test_absence_report_rejects_non_absent_probe_status(probe_status):
    probe = make_absence_probe()
    result = make_absence_result(probe)
    result["status"] = probe_status
    report = make_absence_report([probe], [result])

    assert factory._absence_report_passes(report, [probe]) is False


def test_absence_report_rejects_missing_probe_result():
    probes = [make_absence_probe(), make_absence_probe("AUTO-001-P002")]
    report = make_absence_report(probes[:1])

    assert factory._absence_report_passes(report, probes) is False


def test_absence_report_rejects_duplicate_probe_result_ids():
    probe = make_absence_probe()
    report = make_absence_report(
        [probe],
        [make_absence_result(probe), make_absence_result(probe)],
    )

    assert factory._absence_report_passes(report, [probe]) is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("module", "other.module"),
        ("symbol", "OtherWidget"),
        ("keyword", "different_option"),
        ("scope", "behavioural_novelty"),
        ("return_code", 1),
        ("behavioural_novelty_proven", True),
    ],
)
def test_absence_report_rejects_mismatched_or_untrusted_result_fields(field, value):
    probe = make_absence_probe()
    result = make_absence_result(probe)
    result[field] = value
    report = make_absence_report([probe], [result])

    assert factory._absence_report_passes(report, [probe]) is False


def test_absence_report_rejects_mismatched_method_result():
    probe = {
        "id": "METHOD-P001",
        "probe_type": "method_signature_parameter",
        "module": "click.core",
        "symbol": "Group",
        "method": "add_command",
        "parameter": "aliases",
    }
    result = make_typed_absence_result(probe)
    result["method"] = "some_other_method"

    assert factory._absence_report_passes(
        make_absence_report([probe], [result]),
        [probe],
    ) is False


def test_absence_report_rejects_unknown_or_duplicate_probe_ids():
    probe = make_absence_probe()
    result = make_absence_result(probe)
    result["candidate_id"] = "UNKNOWN-PROBE"
    report = make_absence_report([probe], [result])

    assert factory._absence_report_passes(report, [probe]) is False


def test_absence_report_rejects_incorrect_summary_counts():
    probe = make_absence_probe()
    report = make_absence_report([probe])
    report["summary"]["absent_at_constructor_api"] = 0

    assert factory._absence_report_passes(report, [probe]) is False


def test_absence_report_rejects_claim_of_behavioural_novelty():
    probe = make_absence_probe()
    report = make_absence_report([probe])
    report["behavioural_novelty_claim"] = True

    assert factory._absence_report_passes(report, [probe]) is False

