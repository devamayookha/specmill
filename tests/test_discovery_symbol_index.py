import pytest

from specmill.feature_discovery import (
    FeatureDiscoveryError,
    build_discovery_context,
    evaluate_feature_candidates,
)


def make_inputs():
    analysis = {
        "package_name": "sample",
        "repository_root": "/repo",
        "package_root": "/repo/src/sample",
        "modules": [{
            "path": "sample/a.py",
            "module": "sample.a",
            "classes": ["First", "Second"],
            "functions": [],
            "function_details": [],
        }],
        "public_api": [],
        "test_files": [],
    }

    symbols = [
        {
            "symbol_id": "class:sample.a.First",
            "qualified_name": "sample.a.First",
            "name": "First",
            "kind": "class",
            "source_path": "sample/a.py",
            "line": 1,
            "visibility": "public",
            "exported": True,
            "signature": None,
            "parent_class": None,
        },
        {
            "symbol_id": "class:sample.a.Second",
            "qualified_name": "sample.a.Second",
            "name": "Second",
            "kind": "class",
            "source_path": "sample/a.py",
            "line": 10,
            "visibility": "public",
            "exported": True,
            "signature": None,
            "parent_class": None,
        },
    ]

    inventory = {
        "package_name": "sample",
        "symbols": symbols,
        "tests": [],
        "evidence_links": [],
        "summary": {},
    }

    return analysis, inventory


def test_symbol_outside_compact_limit_remains_valid():
    analysis, inventory = make_inputs()

    context = build_discovery_context(
        analysis=analysis,
        inventory=inventory,
        max_symbols=1,
    )

    assert len(context["symbols"]) == 1
    assert context["evidence_summary"]["included_symbols"] == 1
    assert context["evidence_summary"]["omitted_symbols"] == 1

    # Both complete indexes must retain symbols omitted from compact output.
    assert "sample.a.Second" in context["symbol_reference_index"]
    assert "sample.a.Second" in context["class_reference_index"]

    candidate = {
        "id": "TEST-001",
        "title": "Second symbol feature",
        "description": "Add independently testable behaviour to Second.",
        "user_benefit": "Improves the sample package.",
        "change_type": "feature",
        "affected_modules": ["sample/a.py"],
        "related_symbols": ["sample.a.Second"],
        "acceptance_criteria": [
            "Criterion one.",
            "Criterion two.",
            "Criterion three.",
        ],
        "test_scenarios": [
            "Scenario one.",
            "Scenario two.",
            "Scenario three.",
        ],
        "behaviour_signature": "unique-second-symbol-feature-behaviour",
    }

    result = evaluate_feature_candidates([candidate], context)

    assert result["summary"]["ready_for_absence_verification"] == 1
    assert result["candidates"][0]["status"] == (
        "ready_for_absence_verification"
    )


def test_class_reference_index_includes_251st_class():
    analysis, inventory = make_inputs()

    # Create 251 real class entries. With max_symbols=250, Class250
    # is outside the compact list but must remain in the complete index.
    inventory["symbols"] = [
        {
            "symbol_id": f"class:sample.a.Class{index:03d}",
            "qualified_name": f"sample.a.Class{index:03d}",
            "name": f"Class{index:03d}",
            "kind": "class",
            "source_path": "sample/a.py",
            "line": index + 1,
            "visibility": "public",
            "exported": True,
            "signature": None,
            "parent_class": None,
        }
        for index in range(251)
    ]

    context = build_discovery_context(
        analysis=analysis,
        inventory=inventory,
        max_symbols=250,
    )

    assert len(context["symbols"]) == 250
    assert context["evidence_summary"]["total_symbols"] == 251
    assert context["evidence_summary"]["included_symbols"] == 250
    assert context["evidence_summary"]["omitted_symbols"] == 1

    omitted_class = "sample.a.Class250"
    assert omitted_class not in {
        item["qualified_name"] for item in context["symbols"]
    }
    assert omitted_class in context["symbol_reference_index"]
    assert omitted_class in context["class_reference_index"]
    assert len(context["class_reference_index"]) == 251


def test_malformed_symbol_entries_are_rejected():
    analysis, inventory = make_inputs()
    inventory["symbols"] = ["not-a-symbol-object"]

    with pytest.raises(
        FeatureDiscoveryError,
        match="must be a mapping",
    ):
        build_discovery_context(analysis, inventory)
