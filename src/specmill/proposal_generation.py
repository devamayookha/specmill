"""Provider-independent feature proposal generation for SpecMill."""

import json
import re
from collections.abc import Mapping
from typing import Any, Protocol


class FeatureProposalError(ValueError):
    """Raised when feature proposal generation or validation fails."""


class ProposalProvider(Protocol):
    """Interface implemented by an AI proposal provider."""

    def generate(self, prompt: str) -> str:
        """Generate a textual response from a supplied prompt."""
        ...


def _normalise_signature(value: str) -> str:
    """Normalize behavioural signatures for duplicate detection."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def build_proposal_prompt(
    discovery_context: Mapping[str, Any],
    candidate_count: int = 10,
) -> str:
    """Build a constrained prompt from repository evidence."""

    if candidate_count < 1 or candidate_count > 30:
        raise FeatureProposalError(
            "candidate_count must be between 1 and 30."
        )

    modules = discovery_context.get("modules")
    symbols = discovery_context.get("symbols")
    symbol_index = discovery_context.get("symbol_reference_index")

    if not isinstance(modules, list) or not isinstance(symbols, list):
        raise FeatureProposalError(
            "Discovery context must contain modules and symbols."
        )

    if symbol_index is None:
        symbol_index = [
            item.get("qualified_name")
            for item in symbols
            if isinstance(item, Mapping)
        ]

    if not isinstance(symbol_index, list):
        raise FeatureProposalError("Invalid symbol reference index.")

    module_references = sorted({
        value
        for module in modules
        if isinstance(module, Mapping)
        for value in (module.get("path"), module.get("module"))
        if isinstance(value, str) and value
    })

    symbol_references = sorted({
        value
        for value in symbol_index
        if isinstance(value, str) and value
    })

    tests = discovery_context.get("tests", {})
    test_items = tests.get("items", []) if isinstance(tests, Mapping) else []

    payload = {
        "repository": discovery_context.get("repository", {}),
        "package": discovery_context.get("package", {}),
        "modules": modules,
        "symbols": symbols,
        "symbol_reference_index": symbol_references,
        "tests": test_items,
        "evidence_summary": discovery_context.get(
            "evidence_summary", {}
        ),
    }

    return f"""
You are a senior software architect generating feature-development tasks
for an automated repository task factory.

Analyse the supplied repository evidence and propose exactly
{candidate_count} genuinely different feature-development candidates.

REQUIREMENTS:

1. Propose meaningful new user-facing or developer-facing capabilities.
2. Do not propose bug fixes, cosmetic changes, renaming, or documentation-only work.
3. Each candidate must introduce independently testable behaviour.
4. Do not assume a feature is absent merely because static evidence is missing.
5. Do not claim novelty or behavioural absence without source-level verification.
6. Use only module references from the supplied module inventory.
7. Use only fully qualified symbol names from symbol_reference_index.
8. Prefer symbols with sufficient implementation context in the supplied symbols.
9. Give every feature a distinct behavioural scope.
10. Avoid proposals that are merely different names for the same functionality.
11. Include at least three concrete acceptance criteria.
12. Include at least three independently testable scenarios.
13. Make the implementation scope realistic for a task with reference code,
    feature tests, regression tests and a runnable environment.

OUTPUT FORMAT:

Return ONLY valid JSON. No Markdown fences or explanatory prose.

Use this structure:

{{
  "candidates": [
    {{
      "title": "Feature title",
      "description": "Detailed feature specification",
      "user_benefit": "Concrete benefit",
      "change_type": "feature",
      "affected_modules": ["repository-relative/module.py"],
      "related_symbols": ["package.module.Symbol"],
      "acceptance_criteria": [
        "Concrete criterion 1",
        "Concrete criterion 2",
        "Concrete criterion 3"
      ],
      "test_scenarios": [
        "Independently testable scenario 1",
        "Independently testable scenario 2",
        "Independently testable scenario 3"
      ],
      "behaviour_signature": "unique-normalized-behaviour-description"
    }}
  ]
}}

Do not generate candidate IDs. SpecMill assigns IDs after validation.

REPOSITORY EVIDENCE:

{json.dumps(payload, indent=2, ensure_ascii=False)}
""".strip()


def parse_feature_proposals(
    response: str,
    discovery_context: Mapping[str, Any],
    candidate_count: int = 10,
    id_prefix: str = "AUTO",
) -> list[dict[str, Any]]:
    """Parse and strictly validate model-generated feature proposals."""

    if not isinstance(response, str) or not response.strip():
        raise FeatureProposalError("Provider returned an empty response.")

    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", id_prefix):
        raise FeatureProposalError("Invalid candidate ID prefix.")

    text = response.strip()

    if text.startswith("```"):
        match = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if not match:
            raise FeatureProposalError("Invalid Markdown JSON wrapper.")
        text = match.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FeatureProposalError(
            f"Provider did not return valid JSON: {exc}"
        ) from exc

    if not isinstance(data, Mapping):
        raise FeatureProposalError("Provider response must be a JSON object.")

    candidates = data.get("candidates")

    if not isinstance(candidates, list):
        raise FeatureProposalError(
            "Provider response must contain a candidates list."
        )

    if len(candidates) != candidate_count:
        raise FeatureProposalError(
            f"Expected {candidate_count} proposals; received {len(candidates)}."
        )

    modules = discovery_context.get("modules", [])
    symbols = discovery_context.get("symbols", [])
    symbol_index = discovery_context.get("symbol_reference_index")

    valid_modules = {
        value
        for module in modules
        if isinstance(module, Mapping)
        for value in (module.get("path"), module.get("module"))
        if isinstance(value, str) and value
    }

    if symbol_index is None:
        symbol_index = [
            item.get("qualified_name")
            for item in symbols
            if isinstance(item, Mapping)
        ]

    valid_symbols = {
        value for value in symbol_index
        if isinstance(value, str) and value
    }

    required_strings = (
        "title",
        "description",
        "user_benefit",
        "behaviour_signature",
    )

    seen_signatures = set()
    validated = []

    for index, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, Mapping):
            raise FeatureProposalError(
                f"Proposal {index} must be a JSON object."
            )

        for field in required_strings:
            value = candidate.get(field)
            if not isinstance(value, str) or not value.strip():
                raise FeatureProposalError(
                    f"Proposal {index} has an invalid {field}."
                )

        if candidate.get("change_type") != "feature":
            raise FeatureProposalError(
                f"Proposal {index} is not a feature-development task."
            )

        for field, allowed in (
            ("affected_modules", valid_modules),
            ("related_symbols", valid_symbols),
        ):
            values = candidate.get(field)

            if (
                not isinstance(values, list)
                or not values
                or not all(
                    isinstance(value, str)
                    and value in allowed
                    for value in values
                )
            ):
                raise FeatureProposalError(
                    f"Proposal {index} contains invalid {field}."
                )

        for field in ("acceptance_criteria", "test_scenarios"):
            values = candidate.get(field)

            if (
                not isinstance(values, list)
                or len(values) < 3
                or not all(
                    isinstance(value, str) and value.strip()
                    for value in values
                )
            ):
                raise FeatureProposalError(
                    f"Proposal {index} needs at least three "
                    f"non-empty {field}."
                )

        signature = _normalise_signature(
            candidate["behaviour_signature"]
        )

        if not signature or signature in seen_signatures:
            raise FeatureProposalError(
                f"Proposal {index} has a missing or duplicate "
                "behaviour signature."
            )

        seen_signatures.add(signature)

        result = dict(candidate)
        result["id"] = f"{id_prefix}-{index:03d}"
        validated.append(result)

    return validated


def generate_feature_proposals(
    provider: ProposalProvider,
    discovery_context: Mapping[str, Any],
    candidate_count: int = 10,
    id_prefix: str = "AUTO",
) -> list[dict[str, Any]]:
    """Generate and validate proposals using an injected AI provider."""

    prompt = build_proposal_prompt(
        discovery_context=discovery_context,
        candidate_count=candidate_count,
    )

    try:
        response = provider.generate(prompt)
    except Exception as exc:
        raise FeatureProposalError(
            f"Proposal provider failed: {exc}"
        ) from exc

    return parse_feature_proposals(
        response=response,
        discovery_context=discovery_context,
        candidate_count=candidate_count,
        id_prefix=id_prefix,
    )
