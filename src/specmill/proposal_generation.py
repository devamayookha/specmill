"""Provider-independent feature proposal generation for SpecMill."""

import json
import keyword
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


def _is_dotted_identifier(value: str) -> bool:
    """Return whether a value is a valid dotted Python identifier."""
    if not isinstance(value, str) or not value:
        return False

    parts = value.split(".")

    return all(
        part.isidentifier() and not keyword.iskeyword(part)
        for part in parts
    )


def _module_references(
    modules: list[Any],
) -> tuple[set[str], set[str]]:
    """Return repository-relative paths and importable module names."""

    paths = set()
    importable_modules = set()

    for module in modules:
        if not isinstance(module, Mapping):
            continue

        path = module.get("path")
        module_name = module.get("module")

        if isinstance(path, str) and path:
            paths.add(path)

        if (
            isinstance(module_name, str)
            and _is_dotted_identifier(module_name)
        ):
            importable_modules.add(module_name)

    return paths, importable_modules


def _symbol_references(
    symbols: list[Any],
    symbol_index: Any,
) -> set[str]:
    """Build the allowed fully qualified symbol reference set."""

    if symbol_index is None:
        symbol_index = [
            item.get("qualified_name")
            for item in symbols
            if isinstance(item, Mapping)
        ]

    if not isinstance(symbol_index, list):
        raise FeatureProposalError(
            "Invalid symbol reference index."
        )

    return {
        value
        for value in symbol_index
        if isinstance(value, str) and value
    }



def _class_references(
    symbols: list[Any],
    symbol_references: set[str],
    class_index: Any,
) -> set[str]:
    """Validate the complete class index against known repository symbols."""

    if class_index is None:
        class_index = [
            item.get("qualified_name")
            for item in symbols
            if isinstance(item, Mapping) and item.get("kind") == "class"
        ]

    if (
        not isinstance(class_index, list)
        or not all(isinstance(value, str) and value for value in class_index)
    ):
        raise FeatureProposalError("Invalid class reference index.")

    classes = set(class_index)

    if not classes.issubset(symbol_references):
        raise FeatureProposalError(
            "Class reference index contains symbols absent from the full symbol index."
        )

    compact_kinds = {
        item.get("qualified_name"): item.get("kind")
        for item in symbols
        if (
            isinstance(item, Mapping)
            and isinstance(item.get("qualified_name"), str)
        )
    }
    non_class_entries = {
        qualified_name
        for qualified_name in classes
        if (
            qualified_name in compact_kinds
            and compact_kinds[qualified_name] != "class"
        )
    }

    if non_class_entries:
        raise FeatureProposalError(
            "Class reference index identifies non-class symbols: "
            + ", ".join(sorted(non_class_entries))
        )

    return classes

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
    class_index = discovery_context.get("class_reference_index")

    if not isinstance(modules, list) or not isinstance(symbols, list):
        raise FeatureProposalError(
            "Discovery context must contain modules and symbols."
        )

    module_paths, importable_modules = _module_references(modules)

    if symbol_index is None:
        symbol_index = [
            item.get("qualified_name")
            for item in symbols
            if isinstance(item, Mapping)
        ]

    if not isinstance(symbol_index, list):
        raise FeatureProposalError("Invalid symbol reference index.")

    symbol_references = sorted({
        value
        for value in symbol_index
        if isinstance(value, str) and value
    })

    class_references = sorted(
        _class_references(
            symbols=symbols,
            symbol_references=set(symbol_references),
            class_index=class_index,
        )
    )

    tests = discovery_context.get("tests", {})
    test_items = tests.get("items", []) if isinstance(tests, Mapping) else []

    payload = {
        "repository": discovery_context.get("repository", {}),
        "package": discovery_context.get("package", {}),
        "modules": modules,
        "symbols": symbols,
        "symbol_reference_index": symbol_references,
        "class_reference_index": class_references,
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
5. Do not claim novelty or behavioural absence without runtime verification.
6. Use only repository-relative module paths from the supplied module inventory
   in affected_modules.
7. Use only fully qualified symbol names from symbol_reference_index.
8. Prefer symbols with sufficient implementation context in the supplied symbols.
9. Give every feature a distinct behavioural scope.
10. Avoid proposals that are merely different names for the same functionality.
11. Include at least three concrete acceptance criteria.
12. Include at least three independently testable scenarios.
13. Make the implementation scope realistic for a task with reference code,
    feature tests, regression tests and a runnable environment.

ABSENCE VERIFICATION REQUIREMENTS:

14. Every candidate MUST include at least one absence_probes entry.
15. The current verifier only supports Python constructor-keyword checks.
16. Therefore, propose features that can genuinely be expressed as a new
    constructor keyword on an existing repository class.
17. Do not use function calls, CLI options, methods, properties, or unrelated
    API changes as constructor probes.
18. Each probe must identify an importable module from the supplied module
    inventory.
19. Each probe's symbol must be listed in class_reference_index and in the
    candidate's related_symbols.
20. The keyword must be a plausible new constructor keyword that the existing
    implementation does not currently accept.
21. The kwargs object must contain the proposed keyword.
22. Include enough valid existing constructor arguments to reach the keyword
    validation. Avoid arguments that would cause unrelated constructor errors.
23. Do not claim that an absent constructor keyword proves behavioural novelty.
24. If a feature cannot be meaningfully verified through this mechanism,
    do not propose it.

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
      "related_symbols": ["package.module.ClassName"],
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
      "behaviour_signature": "unique-normalized-behaviour-description",
      "absence_probes": [
        {{
          "module": "package.module",
          "symbol": "ClassName",
          "keyword": "new_keyword",
          "kwargs": {{
            "existing_argument": "valid_value",
            "new_keyword": true
          }}
        }}
      ]
    }}
  ]
}}

IMPORTANT:

- Do not generate candidate IDs. SpecMill assigns candidate and probe IDs.
- Do not generate a probe ID.
- The probe module must be an importable dotted Python module name.
- The probe symbol must be the class name, not a fully qualified name.
- The fully qualified class name must appear in related_symbols.
- The proposed keyword must be present in kwargs.
- Do not fabricate existing constructor arguments.
- Use only the repository evidence supplied below.

REPOSITORY EVIDENCE:

{json.dumps(payload, indent=2, ensure_ascii=False)}
""".strip()


def _validate_absence_probes(
    candidate: Mapping[str, Any],
    candidate_index: int,
    valid_modules: set[str],
    valid_classes: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Validate and assign IDs to constructor-keyword absence probes."""

    probes = candidate.get("absence_probes")

    if not isinstance(probes, list) or not probes:
        raise FeatureProposalError(
            f"Proposal {candidate_index} must contain at least "
            "one absence_probes entry."
        )

    related_symbols = candidate.get("related_symbols", [])
    validated_probes = []
    seen_probes = set()

    for probe_index, probe in enumerate(probes, start=1):
        if not isinstance(probe, Mapping):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "must be a JSON object."
            )

        required = {"module", "symbol", "keyword", "kwargs"}
        missing = required.difference(probe)

        if missing:
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                f"is missing fields: {sorted(missing)}"
            )

        module = probe.get("module")
        symbol = probe.get("symbol")
        proposed_keyword = probe.get("keyword")
        kwargs = probe.get("kwargs")

        if (
            not isinstance(module, str)
            or not _is_dotted_identifier(module)
            or module not in valid_modules
        ):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "references an invalid or unavailable importable module."
            )

        if (
            not isinstance(symbol, str)
            or not symbol.isidentifier()
            or keyword.iskeyword(symbol)
        ):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "has an invalid Python symbol name."
            )

        qualified_symbol = f"{module}.{symbol}"

        if qualified_symbol not in related_symbols:
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "must reference a class listed in related_symbols."
            )

        if (
            valid_classes is not None
            and qualified_symbol not in valid_classes
        ):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "must reference a class, not a function or other symbol."
            )

        if (
            not isinstance(proposed_keyword, str)
            or not proposed_keyword.isidentifier()
            or keyword.iskeyword(proposed_keyword)
        ):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "has an invalid proposed constructor keyword."
            )

        if not isinstance(kwargs, Mapping):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "must contain a kwargs object."
            )

        if proposed_keyword not in kwargs:
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "kwargs must contain the proposed keyword."
            )

        try:
            serialized_kwargs = json.dumps(dict(kwargs))
            normalized_kwargs = json.loads(serialized_kwargs)
        except (TypeError, ValueError) as exc:
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                "contains non-JSON-serializable constructor arguments."
            ) from exc

        probe_identity = (
            module,
            symbol,
            proposed_keyword,
        )

        if probe_identity in seen_probes:
            raise FeatureProposalError(
                f"Proposal {candidate_index} contains duplicate "
                "absence probes."
            )

        seen_probes.add(probe_identity)

        validated_probes.append({
            "id": (
                f"AUTO-{candidate_index:03d}"
                f"-P{probe_index:03d}"
            ),
            "module": module,
            "symbol": symbol,
            "keyword": proposed_keyword,
            "kwargs": normalized_kwargs,
        })

    return validated_probes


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
        raise FeatureProposalError(
            "Provider response must be a JSON object."
        )

    candidates = data.get("candidates")

    if not isinstance(candidates, list):
        raise FeatureProposalError(
            "Provider response must contain a candidates list."
        )

    if len(candidates) != candidate_count:
        raise FeatureProposalError(
            f"Expected {candidate_count} proposals; "
            f"received {len(candidates)}."
        )

    modules = discovery_context.get("modules", [])
    symbols = discovery_context.get("symbols", [])
    symbol_index = discovery_context.get("symbol_reference_index")

    if not isinstance(modules, list) or not isinstance(symbols, list):
        raise FeatureProposalError(
            "Discovery context must contain modules and symbols."
        )

    module_paths, valid_modules = _module_references(modules)

    valid_symbols = _symbol_references(
        symbols=symbols,
        symbol_index=symbol_index,
    )

    class_index = discovery_context.get("class_reference_index")

    valid_classes = _class_references(
        symbols=symbols,
        symbol_references=valid_symbols,
        class_index=class_index,
    )

    valid_modules_and_paths = valid_modules | module_paths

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
            ("affected_modules", valid_modules_and_paths),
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

        result["absence_probes"] = _validate_absence_probes(
            candidate=candidate,
            candidate_index=index,
            valid_modules=valid_modules,
            valid_classes=valid_classes,
        )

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