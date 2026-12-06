import pytest

from specmill.feature_discovery import (
    FeatureDiscoveryError,
    build_discovery_context,
)


@pytest.fixture
def sample_data():
    analysis = {
        "package_name": "demo",
        "repository_root": "/repo",
        "package_root": "/repo/src/demo",
        "modules": [
            {
                "path": "demo/core.py",
                "module": "core",
                "classes": ["Command"],
                "functions": ["run"],
                "function_details": [
                    {"name": "run", "signature": "run()", "line": 10}
                ],
            }
        ],
        "public_api": [
            {"module": "core", "symbol": "Command"}
        ],
        "test_files": ["tests/test_core.py"],
    }

    inventory = {
        "package_name": "demo",
        "symbols": [
            {
                "symbol_id": "class:demo.core.Command",
                "qualified_name": "demo.core.Command",
                "name": "Command",
                "kind": "class",
                "source_path": "demo/core.py",
                "line": 5,
                "visibility": "public",
                "exported": True,
                "signature": None,
                "parent_class": None,
            },
            {
                "symbol_id": "function:demo.core.run",
                "qualified_name": "demo.core.run",
                "name": "run",
                "kind": "function",
                "source_path": "demo/core.py",
                "line": 10,
                "visibility": "public",
                "exported": False,
                "signature": "run()",
                "parent_class": None,
            },
        ],
        "tests": [
            {
                "test_id": "tests/test_core.py::test_run",
                "test_name": "test_run",
                "source_path": "tests/test_core.py",
                "line": 5,
            },
            {
                "test_id": "tests/test_core.py::test_command",
                "test_name": "test_command",
                "source_path": "tests/test_core.py",
                "line": 15,
            },
        ],
        "evidence_links": [
            {
                "symbol_id": "function:demo.core.run",
                "coverage_claim": False,
            }
        ],
        "summary": {"total_symbols": 2},
    }

    repository = {
        "name": "demo",
        "base_commit": "abc123",
    }

    return analysis, inventory, repository


def test_builds_discovery_context(sample_data):
    analysis, inventory, repository = sample_data

    result = build_discovery_context(
        analysis, inventory, repository
    )

    assert result["schema_version"] == "1.0"
    assert result["package"]["name"] == "demo"
    assert result["repository"] == repository
    assert len(result["modules"]) == 1
    assert len(result["symbols"]) == 2
    assert result["class_reference_index"] == ["demo.core.Command"]
    assert result["method_reference_index"] == []
    assert result["function_reference_index"] == ["demo.core.run"]
    assert result["tests"]["total_identified"] == 2


def test_prioritizes_exported_public_symbols(sample_data):
    analysis, inventory, _ = sample_data

    result = build_discovery_context(analysis, inventory)

    assert result["symbols"][0]["name"] == "Command"


def test_counts_static_references_without_claiming_coverage(sample_data):
    analysis, inventory, _ = sample_data

    result = build_discovery_context(analysis, inventory)

    summary = result["evidence_summary"]
    assert summary["total_static_evidence_links"] == 1
    assert summary["symbols_with_static_references"] == 1
    assert summary["coverage_claim"] is False


def test_respects_optional_limits(sample_data):
    analysis, inventory, _ = sample_data

    result = build_discovery_context(
        analysis, inventory, max_symbols=1, max_tests=1
    )

    assert len(result["symbols"]) == 1
    assert result["tests"]["included"] == 1
    assert result["tests"]["total_identified"] == 2


def test_includes_all_symbols_and_tests_by_default(sample_data):
    analysis, inventory, _ = sample_data

    result = build_discovery_context(analysis, inventory)

    assert len(result["symbols"]) == len(inventory["symbols"])
    assert result["tests"]["included"] == len(inventory["tests"])


def test_rejects_missing_analysis_fields(sample_data):
    _, inventory, _ = sample_data

    with pytest.raises(FeatureDiscoveryError):
        build_discovery_context({}, inventory)


def test_rejects_missing_inventory_fields(sample_data):
    analysis, _, _ = sample_data

    with pytest.raises(FeatureDiscoveryError):
        build_discovery_context(analysis, {})


def test_rejects_package_mismatch(sample_data):
    analysis, inventory, _ = sample_data
    inventory["package_name"] = "different"

    with pytest.raises(FeatureDiscoveryError):
        build_discovery_context(analysis, inventory)


@pytest.mark.parametrize(
    ("max_symbols", "max_tests"),
    [(0, 10), (10, 0), (-1, 10), (10, -1)],
)
def test_rejects_nonpositive_limits(
    sample_data, max_symbols, max_tests
):
    analysis, inventory, _ = sample_data

    with pytest.raises(FeatureDiscoveryError):
        build_discovery_context(
            analysis,
            inventory,
            max_symbols=max_symbols,
            max_tests=max_tests,
        )
