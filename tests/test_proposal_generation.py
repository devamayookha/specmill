import json

import pytest

from specmill.proposal_generation import (
    FeatureProposalError,
    _validate_absence_probes,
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
            {"path": "click/types.py", "module": "click.types"},
            {"path": "click/core.py", "module": "click.core"},
            {"path": "click/termui.py", "module": "click.termui"},
            {"path": "click/_termui_impl.py", "module": "click._termui_impl"},
        ],
        "symbols": [
            {"qualified_name": "click.types.Choice", "kind": "class"},
            {"qualified_name": "click.core.Group", "kind": "class"},
            {"qualified_name": "click.core.Group.add_command", "kind": "method"},
            {"qualified_name": "click.termui.prompt", "kind": "function"},
            {"qualified_name": "click._termui_impl.ProgressBar", "kind": "class"},
        ],
        "symbol_reference_index": [
            "click.types.Choice",
            "click.types.Hidden",
            "click.core.Group",
            "click.core.Group.add_command",
            "click.termui.prompt",
            "click.termui.confirm",
            "click._termui_impl.ProgressBar",
        ],
        "class_reference_index": [
            "click.types.Choice",
            "click.types.Hidden",
            "click.core.Group",
            "click._termui_impl.ProgressBar",
        ],
        "method_reference_index": [
            "click.core.Group.add_command",
        ],
        "function_reference_index": [
            "click.termui.prompt",
            "click.termui.confirm",
        ],
        "tests": {"items": []},
        "evidence_summary": {"coverage_claim": False},
    }


def make_candidate(
    title="Feature One",
    symbol="click.types.Choice",
    signature="distinct-feature-one",
    module="click.types",
    keyword="enable_aliases",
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
        "absence_probes": [
            {
                "module": module,
                "symbol": symbol.rsplit(".", 1)[-1],
                "keyword": keyword,
                "kwargs": {
                    "choices": ["one", "two"],
                    keyword: True,
                },
            }
        ],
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
            keyword="enable_suggestions",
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

    assert result[0]["absence_probes"][0]["id"] == (
        "AUTO-001-P001"
    )

    assert result[1]["absence_probes"][0]["id"] == (
        "AUTO-002-P001"
    )


def test_probe_uses_package_qualified_import_path(discovery_context):
    result = parse_feature_proposals(
        response_for(make_candidate()),
        discovery_context,
        candidate_count=1,
    )

    probe = result[0]["absence_probes"][0]

    assert probe["module"] == "click.types"
    assert probe["symbol"] == "Choice"


def test_invented_repository_symbol_is_rejected(discovery_context):
    response = response_for(
        make_candidate(symbol="click.types.Invented")
    )

    with pytest.raises(FeatureProposalError, match="related_symbols"):
        parse_feature_proposals(response, discovery_context, 1)


def test_duplicate_behaviour_signatures_are_rejected(
    discovery_context,
):
    response = response_for(
        make_candidate(signature="same behaviour"),
        make_candidate(
            title="Another Feature",
            signature="same-behaviour",
            keyword="enable_suggestions",
        ),
    )

    with pytest.raises(FeatureProposalError, match="duplicate"):
        parse_feature_proposals(response, discovery_context, 2)


def test_insufficient_acceptance_criteria_are_rejected(
    discovery_context,
):
    candidate = make_candidate()
    candidate["acceptance_criteria"] = ["Only one criterion."]

    with pytest.raises(
        FeatureProposalError,
        match="acceptance_criteria",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_missing_absence_probe_is_rejected(discovery_context):
    candidate = make_candidate()
    del candidate["absence_probes"]

    with pytest.raises(FeatureProposalError, match="absence_probes"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_invalid_probe_module_is_rejected(discovery_context):
    candidate = make_candidate(module="invented.module")

    with pytest.raises(
        FeatureProposalError,
        match="importable module",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_probe_symbol_must_be_related(discovery_context):
    candidate = make_candidate()
    candidate["absence_probes"][0]["symbol"] = "Hidden"

    with pytest.raises(
        FeatureProposalError,
        match="related_symbols",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )

def test_probe_rejects_function_symbols(discovery_context):
    function_name = "click.types.some_function"

    discovery_context["symbols"].append(
        {
            "qualified_name": function_name,
            "kind": "function",
        }
    )

    discovery_context["symbol_reference_index"].append(
        function_name
    )

    candidate = make_candidate(
        symbol=function_name,
    )

    with pytest.raises(
        FeatureProposalError,
        match="class",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_probe_accepts_class_beyond_compact_symbol_limit(
    discovery_context,
):
    class_name = "click.types.HiddenClass"

    # Simulate a class omitted from compact symbols but present
    # in both complete reference indexes.
    discovery_context["symbol_reference_index"].append(class_name)

    discovery_context["class_reference_index"] = [
        "click.types.Choice",
        class_name,
    ]

    candidate = make_candidate(
        symbol=class_name,
        keyword="enable_hidden_feature",
    )

    result = parse_feature_proposals(
        response_for(candidate),
        discovery_context,
        candidate_count=1,
    )

    assert result[0]["related_symbols"] == [class_name]
    assert result[0]["absence_probes"][0]["symbol"] == "HiddenClass"



def test_class_index_must_be_subset_of_symbol_index(discovery_context):
    discovery_context["class_reference_index"].append(
        "click.types.NotIndexed"
    )

    with pytest.raises(
        FeatureProposalError,
        match="absent from the full symbol index",
    ):
        build_proposal_prompt(discovery_context, candidate_count=1)


def test_compact_function_cannot_be_marked_as_a_class(discovery_context):
    function_name = "click.types.some_function"
    discovery_context["symbols"].append({
        "qualified_name": function_name,
        "kind": "function",
    })
    discovery_context["symbol_reference_index"].append(function_name)
    discovery_context["class_reference_index"].append(function_name)

    with pytest.raises(
        FeatureProposalError,
        match="non-class symbols",
    ):
        parse_feature_proposals(
            response_for(make_candidate()),
            discovery_context,
            candidate_count=1,
        )

def test_probe_kwargs_must_contain_keyword(discovery_context):
    candidate = make_candidate()
    candidate["absence_probes"][0]["kwargs"] = {
        "choices": ["one", "two"]
    }

    with pytest.raises(
        FeatureProposalError,
        match="kwargs must contain",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_invalid_probe_keyword_is_rejected(discovery_context):
    candidate = make_candidate()
    candidate["absence_probes"][0]["keyword"] = "not-valid"

    with pytest.raises(
        FeatureProposalError,
        match="constructor keyword",
    ):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            1,
        )


def test_non_serializable_probe_arguments_are_rejected():
    candidate = make_candidate()
    candidate["absence_probes"][0]["kwargs"]["choices"] = object()

    with pytest.raises(
        FeatureProposalError,
        match="JSON-serializable",
    ):
        _validate_absence_probes(
            candidate,
            candidate_index=1,
            valid_modules={"click.types"},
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


def test_prompt_contains_complete_symbol_reference_index(
    discovery_context,
):
    prompt = build_proposal_prompt(
        discovery_context,
        candidate_count=5,
    )

    assert "click.types.Choice" in prompt
    assert "click.types.Hidden" in prompt
    assert "Do not propose bug fixes" in prompt
    assert "independently testable" in prompt
    assert "absence_probes" in prompt
    assert "method_signature_parameter" in prompt
    assert "callable_signature_parameter" in prompt
    assert "method_reference_index" in prompt
    assert "function_reference_index" in prompt
    assert "click_progress_bar_rate" in prompt
    assert "click.types" in prompt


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



def test_method_signature_probe_is_validated(discovery_context):
    candidate = make_candidate(symbol="click.core.Group")
    candidate["related_symbols"] = [
        "click.core.Group",
        "click.core.Group.add_command",
    ]
    candidate["absence_probes"] = [{
        "probe_type": "method_signature_parameter",
        "module": "click.core",
        "symbol": "Group",
        "method": "add_command",
        "parameter": "aliases",
    }]

    result = parse_feature_proposals(
        response_for(candidate),
        discovery_context,
        candidate_count=1,
    )

    probe = result[0]["absence_probes"][0]
    assert probe["probe_type"] == "method_signature_parameter"
    assert probe["id"] == "AUTO-001-P001"
    assert probe["method"] == "add_command"
    assert probe["parameter"] == "aliases"


def test_callable_signature_probe_accepts_function_target(discovery_context):
    candidate = make_candidate(symbol="click.termui.prompt")
    candidate["absence_probes"] = [{
        "probe_type": "callable_signature_parameter",
        "module": "click.termui",
        "symbol": "prompt",
        "parameter": "max_attempts",
    }]

    result = parse_feature_proposals(
        response_for(candidate),
        discovery_context,
        candidate_count=1,
    )

    assert result[0]["absence_probes"][0]["probe_type"] == (
        "callable_signature_parameter"
    )


def test_format_template_probe_is_restricted_to_allowlist(discovery_context):
    candidate = make_candidate(symbol="click._termui_impl.ProgressBar")
    candidate["absence_probes"] = [{
        "probe_type": "format_template_token",
        "probe_key": "click_progress_bar_rate",
        "module": "click._termui_impl",
        "symbol": "ProgressBar",
        "method": "format_progress_line",
        "template": "%(label)s %(rate)s",
    }]

    result = parse_feature_proposals(
        response_for(candidate),
        discovery_context,
        candidate_count=1,
    )

    assert result[0]["absence_probes"][0]["probe_key"] == (
        "click_progress_bar_rate"
    )


@pytest.mark.parametrize(
    "mutations",
    [
        {"method": "not_a_related_method"},
        {"parameter": "not-valid"},
    ],
)
def test_method_probe_rejects_unindexed_or_invalid_targets(
    discovery_context, mutations
):
    probe = {
        "probe_type": "method_signature_parameter",
        "module": "click.core",
        "symbol": "Group",
        "method": "add_command",
        "parameter": "aliases",
    }
    probe.update(mutations)
    candidate = make_candidate(symbol="click.core.Group")
    candidate["related_symbols"] = ["click.core.Group"]
    candidate["absence_probes"] = [probe]

    with pytest.raises(FeatureProposalError):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            candidate_count=1,
        )


def test_callable_probe_rejects_unrelated_function(discovery_context):
    candidate = make_candidate(symbol="click.termui.prompt")
    candidate["related_symbols"] = ["click.termui.confirm"]
    candidate["absence_probes"] = [{
        "probe_type": "callable_signature_parameter",
        "module": "click.termui",
        "symbol": "prompt",
        "parameter": "max_attempts",
    }]

    with pytest.raises(FeatureProposalError, match="related_symbols"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            candidate_count=1,
        )



def test_callable_probe_rejects_symbol_not_indexed_as_function(discovery_context):
    discovery_context["function_reference_index"].remove("click.termui.prompt")
    candidate = make_candidate(symbol="click.termui.prompt")
    candidate["absence_probes"] = [{
        "probe_type": "callable_signature_parameter",
        "module": "click.termui",
        "symbol": "prompt",
        "parameter": "max_attempts",
    }]

    with pytest.raises(FeatureProposalError, match="indexed repository function"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            candidate_count=1,
        )


def test_method_probe_rejects_symbol_not_indexed_as_method(discovery_context):
    discovery_context["method_reference_index"].clear()
    candidate = make_candidate(symbol="click.core.Group")
    candidate["related_symbols"] = [
        "click.core.Group",
        "click.core.Group.add_command",
    ]
    candidate["absence_probes"] = [{
        "probe_type": "method_signature_parameter",
        "module": "click.core",
        "symbol": "Group",
        "method": "add_command",
        "parameter": "aliases",
    }]

    with pytest.raises(FeatureProposalError, match="indexed class method"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            candidate_count=1,
        )

def test_unknown_probe_type_is_rejected(discovery_context):
    candidate = make_candidate()
    candidate["absence_probes"][0]["probe_type"] = "execute_python"

    with pytest.raises(FeatureProposalError, match="unsupported probe_type"):
        parse_feature_proposals(
            response_for(candidate),
            discovery_context,
            candidate_count=1,
        )


def test_constructor_probe_remains_backward_compatible(discovery_context):
    result = parse_feature_proposals(
        response_for(make_candidate()),
        discovery_context,
        candidate_count=1,
    )

    probe = result[0]["absence_probes"][0]
    assert probe["probe_type"] == "constructor_keyword"
    assert probe["keyword"] == "enable_aliases"

def test_invalid_candidate_count_is_rejected(discovery_context):
    with pytest.raises(FeatureProposalError):
        build_proposal_prompt(
            discovery_context,
            candidate_count=0,
        )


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