import pytest

from specmill.feature_discovery import (
    FeatureDiscoveryError,
    evaluate_feature_candidates,
)


@pytest.fixture
def discovery_context():
    return {
        "modules": [
            {"path": "click/types.py", "module": "types"},
            {"path": "click/core.py", "module": "core"},
        ],
        "symbols": [
            {"qualified_name": "click.types.Choice"},
            {"qualified_name": "click.types.Path"},
            {"qualified_name": "click.core.Group"},
        ],
    }


@pytest.fixture
def valid_candidate():
    return {
        "id": "FEATURE-001",
        "title": "Choice aliases",
        "description": "Allow alternative inputs to map to canonical choices.",
        "user_benefit": "Users can retain shorter and backward-compatible CLI inputs.",
        "change_type": "feature",
        "affected_modules": ["click/types.py"],
        "related_symbols": ["click.types.Choice"],
        "acceptance_criteria": [
            "An alias resolves to its canonical choice.",
            "Canonical choice values are returned.",
            "Unknown aliases produce a clear validation error.",
        ],
        "test_scenarios": [
            "Resolve a valid alias.",
            "Reject an unknown alias.",
            "Preserve existing canonical choice behaviour.",
        ],
        "behaviour_signature": "Choice aliases resolve inputs to canonical values",
    }


def test_accepts_structurally_valid_candidate(
    discovery_context, valid_candidate
):
    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["summary"]["ready_for_absence_verification"] == 1
    candidate = result["candidates"][0]

    assert candidate["status"] == "ready_for_absence_verification"
    assert candidate["novelty_status"] == "unverified"
    assert candidate["semantic_distinctness_status"] == "requires_review"


def test_rejects_bug_fix_candidate(discovery_context, valid_candidate):
    valid_candidate["change_type"] = "bug_fix"

    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    candidate = result["candidates"][0]

    assert candidate["status"] == "rejected"
    assert candidate["checks"]["feature_scope"] is False


def test_rejects_unknown_module(discovery_context, valid_candidate):
    valid_candidate["affected_modules"] = ["click/unknown.py"]

    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["candidates"][0]["status"] == "rejected"
    assert result["candidates"][0]["checks"]["module_references_valid"] is False


def test_rejects_unknown_symbol(discovery_context, valid_candidate):
    valid_candidate["related_symbols"] = ["click.types.Unknown"]

    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["candidates"][0]["status"] == "rejected"
    assert result["candidates"][0]["checks"]["symbol_references_valid"] is False


def test_rejects_insufficient_acceptance_criteria(
    discovery_context, valid_candidate
):
    valid_candidate["acceptance_criteria"] = ["Only one criterion"]

    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["candidates"][0]["checks"]["acceptance_criteria_sufficient"] is False


def test_rejects_insufficient_test_scenarios(
    discovery_context, valid_candidate
):
    valid_candidate["test_scenarios"] = ["Only one test"]

    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["candidates"][0]["checks"]["test_scenarios_sufficient"] is False


def test_rejects_duplicate_candidate_ids(
    discovery_context, valid_candidate
):
    second = dict(valid_candidate)
    second["title"] = "Another feature"
    second["behaviour_signature"] = "Different behaviour"

    result = evaluate_feature_candidates(
        [valid_candidate, second], discovery_context
    )

    assert all(
        candidate["status"] == "rejected"
        for candidate in result["candidates"]
    )


def test_rejects_duplicate_behaviour_signatures(
    discovery_context, valid_candidate
):
    second = dict(valid_candidate)
    second["id"] = "FEATURE-002"
    second["title"] = "Duplicate feature"

    result = evaluate_feature_candidates(
        [valid_candidate, second], discovery_context
    )

    assert all(
        candidate["status"] == "rejected"
        for candidate in result["candidates"]
    )


def test_signature_comparison_ignores_case_and_whitespace(
    discovery_context, valid_candidate
):
    second = dict(valid_candidate)
    second["id"] = "FEATURE-002"
    second["behaviour_signature"] = (
        "  CHOICE ALIASES   RESOLVE INPUTS TO CANONICAL VALUES  "
    )

    result = evaluate_feature_candidates(
        [valid_candidate, second], discovery_context
    )

    assert result["summary"]["rejected"] == 2


def test_rejects_non_mapping_candidate(discovery_context):
    result = evaluate_feature_candidates(
        ["not a candidate"], discovery_context
    )

    assert result["summary"]["rejected"] == 1


def test_rejects_invalid_candidate_collection(discovery_context):
    with pytest.raises(FeatureDiscoveryError):
        evaluate_feature_candidates(
            "not a list", discovery_context
        )


def test_does_not_claim_novelty_or_distinctness(
    discovery_context, valid_candidate
):
    result = evaluate_feature_candidates(
        [valid_candidate], discovery_context
    )

    assert result["novelty_claim"] is False
    assert result["semantic_distinctness_claim"] is False
