from specmill.regression_selection import (
    RegressionSelectionError,
    select_regression_tests,
)


def test_selects_symbol_related_regression_tests(tmp_path):
    repository = tmp_path / "repo"
    tests = repository / "tests"

    tests.mkdir(parents=True)

    (tests / "conftest.py").write_text(
        "import pytest\n",
        encoding="utf-8",
    )

    (tests / "test_feature.py").write_text(
        "from demo.core import Feature\n\n"
        "def test_feature_default():\n"
        "    assert Feature() is not None\n\n"
        "def test_feature_custom():\n"
        "    assert Feature() is not None\n",
        encoding="utf-8",
    )

    (tests / "test_unrelated.py").write_text(
        "def test_unrelated():\n"
        "    assert True\n",
        encoding="utf-8",
    )

    candidate = {
        "affected_modules": ["src/demo/core.py"],
        "related_symbols": ["demo.core.Feature"],
    }

    analysis = {
        "modules": [{
            "path": "src/demo/core.py",
            "module": "core",
        }],
    }

    inventory = {
        "symbols": [{
            "qualified_name": "demo.core.Feature",
            "source_path": "src/demo/core.py",
        }],
        "tests": [
            {
                "test_id": "tests/test_feature.py::test_feature_default@3",
                "source_path": "tests/test_feature.py",
                "test_name": "test_feature_default",
                "referenced_symbols": [{
                    "qualified_name": "demo.core.Feature",
                }],
            },
            {
                "test_id": "tests/test_feature.py::test_feature_custom@6",
                "source_path": "tests/test_feature.py",
                "test_name": "test_feature_custom",
                "referenced_symbols": [{
                    "qualified_name": "demo.core.Feature",
                }],
            },
            {
                "test_id": "tests/test_unrelated.py::test_unrelated@1",
                "source_path": "tests/test_unrelated.py",
                "test_name": "test_unrelated",
                "referenced_symbols": [],
            },
        ],
    }

    result = select_regression_tests(
        repository,
        candidate,
        analysis,
        inventory,
    )

    assert len(result["node_ids"]) == 2
    assert "tests/test_feature.py::test_feature_default" in result["node_ids"]
    assert "tests/test_unrelated.py" not in result["regression_tests"]
    assert "conftest.py" in result["support_files"]
    assert result["coverage_claim"] is False


def test_fails_closed_when_no_related_tests_exist(tmp_path):
    repository = tmp_path / "repo"
    (repository / "tests").mkdir(parents=True)

    result_analysis = {
        "modules": [{"path": "src/demo/core.py", "module": "core"}],
    }

    result_inventory = {
        "symbols": [{
            "qualified_name": "demo.core.Feature",
            "source_path": "src/demo/core.py",
        }],
        "tests": [],
    }

    candidate = {
        "affected_modules": ["src/demo/core.py"],
        "related_symbols": ["demo.core.Feature"],
    }

    try:
        select_regression_tests(
            repository,
            candidate,
            result_analysis,
            result_inventory,
        )
    except RegressionSelectionError as exc:
        assert "No existing regression tests" in str(exc)
    else:
        raise AssertionError("Expected regression selection to fail closed.")