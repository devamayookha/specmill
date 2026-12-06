from specmill.regression_selection import (
    RegressionSelectionError,
    select_regression_tests,
)


def _fixture_repository(tmp_path):
    repository = tmp_path / "repo"
    tests = repository / "tests"
    tests.mkdir(parents=True)

    (tests / "conftest.py").write_text("import pytest\n", encoding="utf-8")
    (tests / "test_feature.py").write_text(
        "from demo.core import Feature\n\n"
        "def test_feature_default():\n"
        "    assert Feature() is not None\n\n"
        "def test_feature_custom():\n"
        "    assert Feature() is not None\n\n"
        "def test_unrelated_class():\n"
        "    assert Other() is not None\n",
        encoding="utf-8",
    )
    (tests / "test_other.py").write_text(
        "def test_other():\n    assert True\n",
        encoding="utf-8",
    )

    candidate = {
        "affected_modules": ["src/demo/core.py"],
        "related_symbols": ["demo.core.Feature"],
    }
    analysis = {
        "modules": [{"path": "src/demo/core.py", "module": "demo.core"}],
    }
    inventory = {
        "symbols": [
            {"qualified_name": "demo.core.Feature", "source_path": "src/demo/core.py"},
            {"qualified_name": "demo.core.Other", "source_path": "src/demo/core.py"},
            {"qualified_name": "demo.core.Helper", "source_path": "src/demo/core.py"},
        ],
        "tests": [
            {
                "test_id": "tests/test_feature.py::test_feature_default@3",
                "source_path": "tests/test_feature.py",
                "test_name": "test_feature_default",
                "referenced_symbols": [{"qualified_name": "demo.core.Feature"}],
            },
            {
                "test_id": "tests/test_feature.py::test_feature_custom@6",
                "source_path": "tests/test_feature.py",
                "test_name": "test_feature_custom",
                "referenced_symbols": [{"qualified_name": "demo.core.Feature"}],
            },
            {
                "test_id": "tests/test_feature.py::test_unrelated_class@9",
                "source_path": "tests/test_feature.py",
                "test_name": "test_unrelated_class",
                "referenced_symbols": [{"qualified_name": "demo.core.Other"}],
            },
            {
                "test_id": "tests/test_other.py::test_other@1",
                "source_path": "tests/test_other.py",
                "test_name": "test_other",
                "referenced_symbols": [],
            },
        ],
    }
    return repository, candidate, analysis, inventory


def test_selects_only_direct_symbol_linked_tests_and_preserves_conftest(tmp_path):
    repository, candidate, analysis, inventory = _fixture_repository(tmp_path)

    result = select_regression_tests(repository, candidate, analysis, inventory)

    assert result["node_ids"] == [
        "tests/test_feature.py::test_feature_custom",
        "tests/test_feature.py::test_feature_default",
    ]
    assert result["selection_method"] == "direct_symbol_reference_only"
    assert result["coverage_claim"] is False
    assert result["contextual_candidates"] == [
        {
            "node_id": "tests/test_feature.py::test_unrelated_class",
            "source_path": "tests/test_feature.py",
            "test_name": "test_unrelated_class",
            "match_type": "same_affected_module_context_only",
            "matched_symbols": ["demo.core.Other"],
            "packaged_as_regression": False,
        }
    ]
    assert "test_feature.py" in result["regression_tests"]
    assert "test_other.py" not in result["regression_tests"]
    assert "conftest.py" in result["support_files"]
    assert all(
        item["match_type"] == "direct_symbol_reference"
        for item in result["selected_tests"]
    )


def test_fails_closed_when_only_same_module_contextual_tests_exist(tmp_path):
    repository, candidate, analysis, inventory = _fixture_repository(tmp_path)
    inventory["tests"] = [inventory["tests"][2]]

    try:
        select_regression_tests(repository, candidate, analysis, inventory)
    except RegressionSelectionError as exc:
        assert "Only same-module contextual references" in str(exc)
    else:
        raise AssertionError("Expected selector to reject weak contextual matches.")


def test_fails_closed_when_no_related_tests_exist(tmp_path):
    repository, candidate, analysis, inventory = _fixture_repository(tmp_path)
    inventory["tests"] = [inventory["tests"][3]]

    try:
        select_regression_tests(repository, candidate, analysis, inventory)
    except RegressionSelectionError as exc:
        assert "No existing regression tests" in str(exc)
    else:
        raise AssertionError("Expected regression selection to fail closed.")


def test_max_tests_caps_only_direct_matches(tmp_path):
    repository, candidate, analysis, inventory = _fixture_repository(tmp_path)
    result = select_regression_tests(
        repository, candidate, analysis, inventory, max_tests=1
    )

    assert len(result["node_ids"]) == 1
    assert result["node_ids"][0] == "tests/test_feature.py::test_feature_custom"
    assert len(result["contextual_candidates"]) == 1


def test_rejects_invalid_candidate_symbols(tmp_path):
    repository, candidate, analysis, inventory = _fixture_repository(tmp_path)
    candidate["related_symbols"] = ["", 42]

    try:
        select_regression_tests(repository, candidate, analysis, inventory)
    except RegressionSelectionError as exc:
        assert "related_symbols must contain strings" in str(exc)
    else:
        raise AssertionError("Expected invalid candidate symbols to be rejected.")
