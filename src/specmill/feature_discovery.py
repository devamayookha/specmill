"""Build evidence-backed context for automated feature discovery."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any


class FeatureDiscoveryError(ValueError):
    """Raised when repository analysis cannot support discovery."""


def build_discovery_context(
    analysis: Mapping[str, Any],
    inventory: Mapping[str, Any],
    repository: Mapping[str, Any] | None = None,
    max_symbols: int = 250,
    max_tests: int = 250,
) -> dict[str, Any]:
    """Build a compact, evidence-backed repository profile.

    This prepares repository information for a feature-proposal generator.
    It does not claim that a feature is absent or that a symbol is covered
    by tests.
    """

    if max_symbols < 1 or max_tests < 1:
        raise FeatureDiscoveryError(
            "max_symbols and max_tests must be positive integers."
        )

    required_analysis = {
        "package_name",
        "repository_root",
        "package_root",
        "modules",
        "public_api",
        "test_files",
    }

    missing = required_analysis.difference(analysis)
    if missing:
        raise FeatureDiscoveryError(
            f"Repository analysis is missing fields: {sorted(missing)}"
        )

    required_inventory = {"symbols", "tests", "evidence_links", "summary"}
    missing = required_inventory.difference(inventory)

    if missing:
        raise FeatureDiscoveryError(
            f"Capability inventory is missing fields: {sorted(missing)}"
        )

    modules = analysis["modules"]
    symbols = inventory["symbols"]
    tests = inventory["tests"]
    evidence_links = inventory["evidence_links"]

    if not all(
        isinstance(value, list)
        for value in (modules, symbols, tests, evidence_links)
    ):
        raise FeatureDiscoveryError("Expected list-valued analysis fields.")

    if not all(
        isinstance(item, Mapping)
        for collection in (modules, symbols, tests, evidence_links)
        for item in collection
    ):
        raise FeatureDiscoveryError(
            "Every module, symbol, test, and evidence link must be a mapping."
        )

    package_name = analysis["package_name"]

    if inventory.get("package_name") != package_name:
        raise FeatureDiscoveryError(
            "Analysis and capability inventory refer to different packages."
        )

    reference_counts = Counter(
        link.get("symbol_id")
        for link in evidence_links
        if isinstance(link, Mapping) and link.get("symbol_id")
    )

    ranked_symbols = sorted(
        symbols,
        key=lambda item: (
            not item.get("exported", False),
            item.get("visibility") != "public",
            item.get("kind", ""),
            item.get("qualified_name", ""),
        ),
    )

    # Keep complete references separately from the compact discovery list.
    symbol_reference_index = sorted({
        symbol["qualified_name"]
        for symbol in symbols
        if isinstance(symbol.get("qualified_name"), str)
        and symbol.get("qualified_name")
    })

    # Keep the complete class inventory separate from the compact symbol list.
    class_reference_index = sorted({
        symbol["qualified_name"]
        for symbol in symbols
        if (
            symbol.get("kind") == "class"
            and isinstance(symbol.get("qualified_name"), str)
            and symbol.get("qualified_name")
        )
    })
    method_reference_index = sorted({
        symbol["qualified_name"]
        for symbol in symbols
        if (
            symbol.get("kind") == "method"
            and isinstance(symbol.get("qualified_name"), str)
            and symbol.get("qualified_name")
        )
    })
    function_reference_index = sorted({
        symbol["qualified_name"]
        for symbol in symbols
        if (
            symbol.get("kind") == "function"
            and isinstance(symbol.get("qualified_name"), str)
            and symbol.get("qualified_name")
        )
    })

    compact_symbols = []

    for symbol in ranked_symbols[:max_symbols]:
        symbol_id = symbol.get("symbol_id")

        compact_symbols.append({
            "symbol_id": symbol_id,
            "qualified_name": symbol.get("qualified_name"),
            "name": symbol.get("name"),
            "kind": symbol.get("kind"),
            "source_path": symbol.get("source_path"),
            "line": symbol.get("line"),
            "visibility": symbol.get("visibility"),
            "exported": symbol.get("exported", False),
            "signature": symbol.get("signature"),
            "parent_class": symbol.get("parent_class"),
            "static_reference_count": reference_counts.get(symbol_id, 0),
        })

    compact_modules = []

    for module in modules:
        compact_modules.append({
            "path": module.get("path"),
            "module": module.get("module"),
            "classes": module.get("classes", []),
            "functions": module.get("functions", []),
            "function_signatures": [
                {
                    "name": item.get("name"),
                    "signature": item.get("signature"),
                    "line": item.get("line"),
                }
                for item in module.get("function_details", [])
            ],
        })

    compact_tests = [
        {
            "test_id": test.get("test_id"),
            "test_name": test.get("test_name"),
            "source_path": test.get("source_path"),
            "line": test.get("line"),
        }
        for test in tests[:max_tests]
    ]

    return {
        "schema_version": "1.0",
        "discovery_method": "deterministic_repository_context",
        "repository": dict(repository or {}),
        "package": {
            "name": package_name,
            "repository_root": analysis["repository_root"],
            "package_root": analysis["package_root"],
        },
        "modules": compact_modules,
        "public_api": analysis["public_api"],
        "symbols": compact_symbols,
        "symbol_reference_index": symbol_reference_index,
        "class_reference_index": class_reference_index,
        "method_reference_index": method_reference_index,
        "function_reference_index": function_reference_index,
        "tests": {
            "total_identified": len(tests),
            "included": len(compact_tests),
            "items": compact_tests,
        },
        "evidence_summary": {
            "total_symbols": len(symbols),
            "included_symbols": len(compact_symbols),
            "omitted_symbols": len(symbols) - len(compact_symbols),
            "total_static_evidence_links": len(evidence_links),
            "symbols_with_static_references": sum(
                1 for symbol in symbols
                if reference_counts.get(symbol.get("symbol_id"), 0) > 0
            ),
            "coverage_claim": False,
        },
        "discovery_constraints": [
            "Do not propose bug fixes as feature-development tasks.",
            "Do not assume that missing static references mean missing tests.",
            "Do not claim a feature is absent based only on static analysis.",
            "Verify proposed behaviour against source code and documentation.",
            "Require independently testable behaviour for every feature.",
        ],
    }


def _normalized_signature(value: str) -> str:
    """Normalize a behaviour signature for exact duplicate detection."""
    return " ".join(value.casefold().split())


def evaluate_feature_candidates(
    candidates: list[Mapping[str, Any]],
    discovery_context: Mapping[str, Any],
) -> dict[str, Any]:
    """Evaluate candidate structure and repository references.

    Passing candidates are eligible for further absence verification.
    This function does not prove novelty or semantic distinctness.
    """

    if not isinstance(discovery_context, Mapping):
        raise FeatureDiscoveryError("Discovery context must be a mapping.")

    if not isinstance(candidates, list):
        raise FeatureDiscoveryError("Candidates must be supplied as a list.")

    modules = discovery_context.get("modules", [])
    symbols = discovery_context.get("symbols", [])

    if not isinstance(modules, list) or not isinstance(symbols, list):
        raise FeatureDiscoveryError(
            "Discovery context has invalid modules or symbols."
        )

    valid_module_refs = set()
    for module in modules:
        if not isinstance(module, Mapping):
            continue
        for key in ("path", "module"):
            value = module.get(key)
            if isinstance(value, str) and value:
                valid_module_refs.add(value)

    reference_index = discovery_context.get("symbol_reference_index")

    # Support older saved discovery contexts without the complete index.
    if reference_index is None:
        valid_symbol_refs = {
            symbol.get("qualified_name")
            for symbol in symbols
            if isinstance(symbol, Mapping)
            and isinstance(symbol.get("qualified_name"), str)
            and symbol.get("qualified_name")
        }
    else:
        if (
            not isinstance(reference_index, list)
            or not all(
                isinstance(value, str) and value
                for value in reference_index
            )
        ):
            raise FeatureDiscoveryError(
                "Discovery context has an invalid symbol reference index."
            )

        valid_symbol_refs = set(reference_index)

    ids = [
        item.get("id")
        for item in candidates
        if isinstance(item, Mapping)
    ]
    id_counts = Counter(
        value for value in ids if isinstance(value, str) and value
    )

    signatures = [
        _normalized_signature(item["behaviour_signature"])
        for item in candidates
        if isinstance(item, Mapping)
        and isinstance(item.get("behaviour_signature"), str)
        and item["behaviour_signature"].strip()
    ]
    signature_counts = Counter(signatures)

    evaluated = []

    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            evaluated.append({
                "id": None,
                "title": None,
                "status": "rejected",
                "issues": ["Candidate must be a mapping."],
                "novelty_status": "unverified",
            })
            continue

        candidate_id = candidate.get("id")
        title = candidate.get("title")
        description = candidate.get("description")
        user_benefit = candidate.get("user_benefit")
        change_type = candidate.get("change_type")

        affected_modules = candidate.get("affected_modules")
        related_symbols = candidate.get("related_symbols")
        acceptance_criteria = candidate.get("acceptance_criteria")
        test_scenarios = candidate.get("test_scenarios")
        signature = candidate.get("behaviour_signature")

        issues = []
        checks = {}

        checks["metadata_complete"] = all(
            isinstance(value, str) and bool(value.strip())
            for value in (candidate_id, title, description, user_benefit)
        )

        if not checks["metadata_complete"]:
            issues.append("ID, title, description and user benefit are required.")

        checks["feature_scope"] = (
            isinstance(change_type, str)
            and change_type.strip().casefold() == "feature"
        )

        if not checks["feature_scope"]:
            issues.append(
                "Only new feature-development tasks are eligible."
            )

        checks["module_references_valid"] = (
            isinstance(affected_modules, list)
            and bool(affected_modules)
            and all(
                isinstance(value, str) and value in valid_module_refs
                for value in affected_modules
            )
        )

        if not checks["module_references_valid"]:
            issues.append(
                "Affected modules must reference existing repository modules."
            )

        checks["symbol_references_valid"] = (
            isinstance(related_symbols, list)
            and bool(related_symbols)
            and all(
                isinstance(value, str) and value in valid_symbol_refs
                for value in related_symbols
            )
        )

        if not checks["symbol_references_valid"]:
            issues.append(
                "Related symbols must reference existing indexed symbols."
            )

        checks["acceptance_criteria_sufficient"] = (
            isinstance(acceptance_criteria, list)
            and len(acceptance_criteria) >= 3
            and all(
                isinstance(value, str) and bool(value.strip())
                for value in acceptance_criteria
            )
        )

        if not checks["acceptance_criteria_sufficient"]:
            issues.append(
                "At least three non-empty acceptance criteria are required."
            )

        checks["test_scenarios_sufficient"] = (
            isinstance(test_scenarios, list)
            and len(test_scenarios) >= 3
            and all(
                isinstance(value, str) and bool(value.strip())
                for value in test_scenarios
            )
        )

        if not checks["test_scenarios_sufficient"]:
            issues.append(
                "At least three non-empty test scenarios are required."
            )

        checks["behaviour_signature_valid"] = (
            isinstance(signature, str) and bool(signature.strip())
        )

        if not checks["behaviour_signature_valid"]:
            issues.append("A behaviour signature is required.")

        checks["unique_id"] = (
            isinstance(candidate_id, str)
            and bool(candidate_id.strip())
            and id_counts[candidate_id] == 1
        )

        if not checks["unique_id"]:
            issues.append("Candidate ID is missing or duplicated.")

        normalized = (
            _normalized_signature(signature)
            if isinstance(signature, str) and signature.strip()
            else None
        )

        checks["unique_behaviour_signature"] = (
            normalized is not None and signature_counts[normalized] == 1
        )

        if not checks["unique_behaviour_signature"]:
            issues.append(
                "Behaviour signature is missing or duplicated."
            )

        ready = all(checks.values())

        evaluated.append({
            "id": candidate_id,
            "title": title,
            "status": (
                "ready_for_absence_verification" if ready else "rejected"
            ),
            "checks": checks,
            "issues": issues,
            "novelty_status": "unverified",
            "semantic_distinctness_status": "requires_review",
        })

    ready_count = sum(
        item.get("status") == "ready_for_absence_verification"
        for item in evaluated
    )

    return {
        "schema_version": "1.0",
        "evaluation_method": "deterministic_structural_checks",
        "novelty_claim": False,
        "semantic_distinctness_claim": False,
        "summary": {
            "total_candidates": len(evaluated),
            "ready_for_absence_verification": ready_count,
            "rejected": len(evaluated) - ready_count,
        },
        "candidates": evaluated,
    }
