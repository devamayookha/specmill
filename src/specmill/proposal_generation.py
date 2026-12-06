"""Provider-independent feature proposal generation for SpecMill."""

import json
import keyword
import re
from collections.abc import Mapping
from typing import Any, Protocol

from specmill.absence_verification import (
    SUPPORTED_PROBE_TYPES,
    _FORMAT_PROBE_ALLOWLIST,
)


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


def _kind_references(
    symbols: list[Any],
    symbol_references: set[str],
    reference_index: Any,
    expected_kind: str,
    label: str,
) -> set[str]:
    """Validate a complete function or method reference index."""

    if reference_index is None:
        reference_index = [
            item.get("qualified_name")
            for item in symbols
            if (
                isinstance(item, Mapping)
                and item.get("kind") == expected_kind
            )
        ]

    if (
        not isinstance(reference_index, list)
        or not all(isinstance(value, str) and value for value in reference_index)
    ):
        raise FeatureProposalError(f"Invalid {label} reference index.")

    references = set(reference_index)

    if not references.issubset(symbol_references):
        raise FeatureProposalError(
            f"{label.capitalize()} reference index contains symbols "
            "absent from the full symbol index."
        )

    compact_kinds = {
        item.get("qualified_name"): item.get("kind")
        for item in symbols
        if (
            isinstance(item, Mapping)
            and isinstance(item.get("qualified_name"), str)
        )
    }
    wrong_kinds = {
        qualified_name
        for qualified_name in references
        if (
            qualified_name in compact_kinds
            and compact_kinds[qualified_name] != expected_kind
        )
    }

    if wrong_kinds:
        raise FeatureProposalError(
            f"{label.capitalize()} reference index identifies wrong symbol kinds: "
            + ", ".join(sorted(wrong_kinds))
        )

    return references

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
    method_index = discovery_context.get("method_reference_index")
    function_index = discovery_context.get("function_reference_index")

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
    method_references = sorted(
        _kind_references(
            symbols=symbols,
            symbol_references=set(symbol_references),
            reference_index=method_index,
            expected_kind="method",
            label="method",
        )
    )
    function_references = sorted(
        _kind_references(
            symbols=symbols,
            symbol_references=set(symbol_references),
            reference_index=function_index,
            expected_kind="function",
            label="function",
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
        "method_reference_index": method_references,
        "function_reference_index": function_references,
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
15. Use only these supported probe_type values:
    constructor_keyword, method_signature_parameter,
    callable_signature_parameter, or format_template_token.
16. A constructor_keyword probe must target a class in class_reference_index,
    use a related_symbols entry, and include the proposed keyword in kwargs.
17. A method_signature_parameter probe must target a class in
    class_reference_index and a method in method_reference_index, with both
    names in related_symbols.
18. A callable_signature_parameter probe must target a function in
    function_reference_index that also appears in related_symbols. Do not
    claim absence when a method or function uses **kwargs; that is inconclusive.
19. The only supported format_template_token probe is probe_key
    "click_progress_bar_rate", targeting click._termui_impl.ProgressBar.
    The runtime uses a fixed, allowlisted template and method; do not provide
    Python snippets, shell commands, arbitrary templates, or method names.
20. Every probe must identify an importable module from the supplied module
    inventory, and its target must appear in related_symbols.
21. Include enough valid existing constructor arguments for constructor probes
    to reach keyword validation. Avoid unrelated constructor errors.
22. An inconclusive, error, wrong-source, timeout, or variadic-kwargs result
    must never be counted as verified absence.
23. Probe results establish only the named API/signature/template gap, not
    behavioural novelty or semantic distinctness.
24. Do not invent probe types or execute arbitrary model-authored code.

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
          "probe_type": "constructor_keyword",
          "module": "package.module",
          "symbol": "ClassName",
          "keyword": "new_keyword",
          "kwargs": {{
            "existing_argument": "valid_value",
            "new_keyword": true
          }}
        }},
        {{
          "probe_type": "method_signature_parameter",
          "module": "package.module",
          "symbol": "ClassName",
          "method": "method_name",
          "parameter": "new_parameter"
        }},
        {{
          "probe_type": "callable_signature_parameter",
          "module": "package.module",
          "symbol": "function_name",
          "parameter": "new_parameter"
        }},
        {{
          "probe_type": "format_template_token",
          "probe_key": "click_progress_bar_rate",
          "module": "click._termui_impl",
          "symbol": "ProgressBar",
          "method": "format_progress_line",
          "template": "%(label)s %(rate)s"
        }}
      ]
    }}
  ]
}}

IMPORTANT:

- Do not generate candidate IDs. SpecMill assigns candidate and probe IDs.
- Do not generate a probe ID.
- Use the exact schema required by each probe_type.
- The probe module must be an importable dotted Python module name.
- For constructor and format-token probes, the target class must be in
  class_reference_index and related_symbols.
- For a method probe, the class and full method name must be in related_symbols.
- For a callable probe, the function name must be in related_symbols.
- For format_template_token, use only the exact allowlisted click_progress_bar_rate
  target and values shown above.
- Do not provide executable source, arbitrary Python, shell commands, or imports.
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
    valid_symbols: set[str] | None = None,
    valid_methods: set[str] | None = None,
    valid_functions: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Validate and assign IDs to allowlisted runtime absence probes."""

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

        probe_type = probe.get("probe_type", "constructor_keyword")
        if (
            not isinstance(probe_type, str)
            or probe_type not in SUPPORTED_PROBE_TYPES
        ):
            raise FeatureProposalError(
                f"Proposal {candidate_index}, probe {probe_index} "
                f"uses unsupported probe_type: {probe_type!r}."
            )

        module = probe.get("module")
        symbol = probe.get("symbol")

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
        normalized = {
            "probe_type": probe_type,
            "module": module,
            "symbol": symbol,
        }

        if probe_type == "constructor_keyword":
            proposed_keyword = probe.get("keyword")
            kwargs = probe.get("kwargs")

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
                    "has an invalid constructor keyword."
                )

            if not isinstance(kwargs, Mapping) or proposed_keyword not in kwargs:
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "kwargs must contain the proposed keyword."
                )

            try:
                normalized_kwargs = json.loads(json.dumps(dict(kwargs)))
            except (TypeError, ValueError) as exc:
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "contains non-JSON-serializable constructor arguments."
                ) from exc

            normalized.update({
                "keyword": proposed_keyword,
                "kwargs": normalized_kwargs,
            })
            identity = (probe_type, module, symbol, proposed_keyword)

        elif probe_type == "method_signature_parameter":
            method = probe.get("method")
            parameter = probe.get("parameter")
            qualified_method = f"{qualified_symbol}.{method}" if isinstance(method, str) else ""

            if (
                not isinstance(method, str)
                or not method.isidentifier()
                or keyword.iskeyword(method)
                or not isinstance(parameter, str)
                or not parameter.isidentifier()
                or keyword.iskeyword(parameter)
            ):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "requires valid method and parameter identifiers."
                )

            if (
                qualified_symbol not in (valid_classes or set())
                or qualified_method not in related_symbols
                or (valid_symbols is not None and qualified_method not in valid_symbols)
                or (valid_methods is not None and qualified_method not in valid_methods)
            ):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "must reference an indexed class method in related_symbols."
                )

            normalized.update({"method": method, "parameter": parameter})
            identity = (probe_type, module, symbol, method, parameter)

        elif probe_type == "callable_signature_parameter":
            parameter = probe.get("parameter")

            if (
                not isinstance(parameter, str)
                or not parameter.isidentifier()
                or keyword.iskeyword(parameter)
            ):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "requires a valid parameter identifier."
                )

            if (
                qualified_symbol not in related_symbols
                or (valid_symbols is not None and qualified_symbol not in valid_symbols)
                or (valid_functions is not None and qualified_symbol not in valid_functions)
            ):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "must target an indexed repository function listed in related_symbols."
                )

            normalized["parameter"] = parameter
            identity = (probe_type, module, symbol, parameter)

        else:  # format_template_token
            probe_key = probe.get("probe_key")
            if not isinstance(probe_key, str):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "requires a string format probe_key."
                )
            definition = _FORMAT_PROBE_ALLOWLIST.get(probe_key)

            if definition is None:
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "uses a format probe outside the runtime allowlist."
                )

            if (
                module != definition["module"]
                or symbol != definition["symbol"]
                or probe.get("method") != definition["method"]
                or probe.get("template") != definition["template"]
                or qualified_symbol not in related_symbols
                or (
                    valid_classes is not None
                    and qualified_symbol not in valid_classes
                )
            ):
                raise FeatureProposalError(
                    f"Proposal {candidate_index}, probe {probe_index} "
                    "does not match the allowlisted format-template target."
                )

            normalized.update({
                "probe_key": probe_key,
                "method": definition["method"],
                "template": definition["template"],
            })
            identity = (probe_type, probe_key)

        if identity in seen_probes:
            raise FeatureProposalError(
                f"Proposal {candidate_index} contains duplicate absence probes."
            )

        seen_probes.add(identity)
        normalized["id"] = (
            f"AUTO-{candidate_index:03d}-P{probe_index:03d}"
        )
        validated_probes.append(normalized)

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
    valid_methods = _kind_references(
        symbols=symbols,
        symbol_references=valid_symbols,
        reference_index=discovery_context.get("method_reference_index"),
        expected_kind="method",
        label="method",
    )
    valid_functions = _kind_references(
        symbols=symbols,
        symbol_references=valid_symbols,
        reference_index=discovery_context.get("function_reference_index"),
        expected_kind="function",
        label="function",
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
            valid_symbols=valid_symbols,
            valid_methods=valid_methods,
            valid_functions=valid_functions,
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