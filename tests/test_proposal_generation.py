import json

import pytest

from specmill.proposal_generation import (
    FeatureProposalError,
    build_proposal_prompt,
    generate_feature_proposals,
    parse_feature_proposals,
)


@pytest.fixture
def discovery_context():
    return {
        "repository": {"name": "click"},
        "package": {"name": "click"},
        "modules": [
            {"path": "click/types.py", "module": "types"}
        ],
        "symbols": [
            {"qualified_name": "click.types.Choice"}
        ],
        "symbol_reference_index": [
            "click.types.Choice",
            "click.types.Hidden",
        ],
        "tests": {"items": []},
        "evidence_summary": {"coverage_claim": False},
    }


def make_candidate(
    title="Feature One",
    symbol="click.types.Choice",
    signature="distinct-feature-one",
):
    return {
        "title": title,
        "description": f"Introduce {title} behaviour.",
        "user_benefit": "Improves developer productivity.",
        "change_type": "feature",
        "affected_modules": ["click/types.py"],
        "related_symbols": [symbol],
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
        "behaviour_signature": signature,
    }


class FakeProvider:
    def __init__(self, response):
        self.response = response
        self.received_prompt = None

    def generate(self, prompt):
        self.received_prompt = prompt
        return self.response


def response_for(*candidates):
    return json.dumps({"candidates": list(candidates)})


def test_valid_proposals_receive_automatic_ids(discovery_context):
    response = response_for(
        make_candidate(),
        make_candidate(
            title="Feature Two",
            signature="distinct-feature-two",
        ),
    )

    result = parse_feature_proposals(
        response,
        discovery_context,
        candidate_count=2,
        id_prefix="CLICK",
    )

    assert len(result) == 2
    assert result[0]["id"] == "CLICK-001"
    assert result[1]["id"] == "CLICK-002"


def test_invented_repository_symbol_is_rejected(discovery_context):
    response = response_for(
        make_candidate(symbol="click.types.Invented")
    )

    with pytest.raises(FeatureProposalError, match="related_symbols"):
        parse_feature_proposals(response, discovery_context, 1)


def test_duplicate_behaviour_signatures_are_rejected(discovery_context):
    response = response_for(
        make_candidate(signature="same behaviour"),
        make_candidate(
            title="Another Feature",
            signature="same-behaviour",
        ),
    )

    with pytest.raises(FeatureProposalError, match="duplicate"):
        parse_feature_proposals(response, discovery_context, 2)


def test_insufficient_acceptance_criteria_are_rejected(discovery_context):
    candidate = make_candidate()
    candidate["acceptance_criteria"] = ["Only one criterion."]

    with pytest.raises(FeatureProposalError, match="acceptance_criteria"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_malformed_json_is_rejected(discovery_context):
    with pytest.raises(FeatureProposalError, match="valid JSON"):
        parse_feature_proposals(
            "{not valid json}",
            discovery_context,
            1,
        )


def test_incorrect_proposal_count_is_rejected(discovery_context):
    with pytest.raises(FeatureProposalError, match="Expected 2"):
        parse_feature_proposals(
            response_for(make_candidate()),
            discovery_context,
            2,
        )


def test_provider_failure_is_wrapped(discovery_context):
    class FailingProvider:
        def generate(self, prompt):
            raise RuntimeError("Provider unavailable")

    with pytest.raises(FeatureProposalError, match="provider failed"):
        generate_feature_proposals(
            FailingProvider(),
            discovery_context,
            candidate_count=1,
        )


def test_prompt_contains_complete_symbol_reference_index(discovery_context):
    prompt = build_proposal_prompt(discovery_context, candidate_count=5)

    assert "click.types.Choice" in prompt
    assert "click.types.Hidden" in prompt
    assert "Do not propose bug fixes" in prompt
    assert "independently testable" in prompt


def test_provider_receives_prompt_and_returns_validated_proposals(
    discovery_context,
):
    provider = FakeProvider(
        response_for(make_candidate())
    )

    result = generate_feature_proposals(
        provider,
        discovery_context,
        candidate_count=1,
    )

    assert result[0]["id"] == "AUTO-001"
    assert provider.received_prompt is not None
    assert "REPOSITORY EVIDENCE" in provider.received_prompt


def test_invalid_candidate_count_is_rejected(discovery_context):
    with pytest.raises(FeatureProposalError):
        build_proposal_prompt(discovery_context, candidate_count=0)


def test_markdown_wrapped_json_is_supported(discovery_context):
    response = (
        "```json\n"
        + response_for(make_candidate())
        + "\n```"
    )

    result = parse_feature_proposals(
        response,
        discovery_context,
        candidate_count=1,
    )

    assert result[0]["id"] == "AUTO-001"

