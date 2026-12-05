"""Select repository regression tests using static symbol evidence."""

from __future__ import annotations

import ast

from pathlib import Path, PurePosixPath
from collections.abc import Mapping
from typing import Any


class RegressionSelectionError(ValueError):
    """Raised when relevant regression tests cannot be selected."""


def _safe_test_file(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or value.startswith("/")
    ):
        raise RegressionSelectionError(f"Unsafe test path: {value!r}")

    path = PurePosixPath(value)

    if (
        path.is_absolute()
        or path.as_posix() != value
        or any(part in ("", ".", "..") for part in path.parts)
        or not path.parts[0] == "tests"
        or path.suffix != ".py"
        or "__pycache__" in path.parts
    ):
        raise RegressionSelectionError(f"Unsafe test path: {value!r}")

    return value


def _symbol_matches(candidate_symbol: str, tested_symbol: str) -> bool:
    """Match a referenced API symbol or its members."""

    return (
        tested_symbol == candidate_symbol
        or tested_symbol.startswith(candidate_symbol + ".")
    )


def select_regression_tests(
    repository_path: str | Path,
    candidate: Mapping[str, Any],
    analysis: Mapping[str, Any],
    inventory: Mapping[str, Any],
    max_tests: int = 15,
) -> dict[str, Any]:
    """Select tests related to the candidate's affected symbols/modules.

    Static references are relevance evidence, not test coverage proof.
    Candidates without identifiable existing regression tests fail closed.
    """

    if max_tests < 1:
        raise RegressionSelectionError("max_tests must be positive.")

    if not isinstance(candidate, Mapping):
        raise RegressionSelectionError("candidate must be a mapping.")

    if not isinstance(analysis, Mapping) or not isinstance(inventory, Mapping):
        raise RegressionSelectionError("Invalid repository analysis or inventory.")

    repository = Path(repository_path).expanduser().resolve()
    tests_root = repository / "tests"

    if not tests_root.is_dir():
        raise RegressionSelectionError("Repository has no tests directory.")

    affected = candidate.get("affected_modules", [])
    related = candidate.get("related_symbols", [])

    if not isinstance(affected, list) or not affected:
        raise RegressionSelectionError("Candidate has no affected modules.")

    if not isinstance(related, list) or not related:
        raise RegressionSelectionError("Candidate has no related symbols.")

    modules = analysis.get("modules", [])
    symbols = inventory.get("symbols", [])
    tests = inventory.get("tests", [])

    if not all(isinstance(items, list) for items in (modules, symbols, tests)):
        raise RegressionSelectionError("Repository inventory has invalid list fields.")

    module_paths = set()

    for module in modules:
        if not isinstance(module, Mapping):
            continue

        path = module.get("path")
        module_name = module.get("module")

        if path in affected or module_name in affected:
            if isinstance(path, str):
                module_paths.add(path)

    # Map candidate symbols to their implementation source paths.
    symbol_paths: dict[str, str] = {}

    for symbol in symbols:
        if not isinstance(symbol, Mapping):
            continue

        qualified = symbol.get("qualified_name")
        source_path = symbol.get("source_path")

        if isinstance(qualified, str) and isinstance(source_path, str):
            symbol_paths[qualified] = source_path

            for candidate_symbol in related:
                if (
                    isinstance(candidate_symbol, str)
                    and _symbol_matches(candidate_symbol, qualified)
                ):
                    module_paths.add(source_path)

    candidate_symbols = set(related)

    selected = []

    for record in tests:
        if not isinstance(record, Mapping):
            continue

        raw_path = record.get("source_path")
        test_name = record.get("test_name")
        test_id = record.get("test_id")

        if not isinstance(raw_path, str) or not raw_path.startswith("tests/"):
            continue

        relative_path = _safe_test_file(raw_path)

        if not isinstance(test_name, str) or not test_name.startswith("test_"):
            continue

        references = record.get("referenced_symbols", [])

        if not isinstance(references, list):
            continue

        score = 0
        matched_symbols = []

        for reference in references:
            if not isinstance(reference, Mapping):
                continue

            qualified = reference.get("qualified_name")
            if not isinstance(qualified, str):
                continue

            if any(
                _symbol_matches(candidate_symbol, qualified)
                for candidate_symbol in candidate_symbols
            ):
                score += 10
                matched_symbols.append(qualified)
                continue

            source_path = symbol_paths.get(qualified)
            if source_path and source_path in module_paths:
                score += 2
                matched_symbols.append(qualified)

        if score == 0:
            continue

        source_file = repository / PurePosixPath(relative_path)

        if not source_file.is_file():
            raise RegressionSelectionError(
                f"Inventory references a missing test file: {relative_path}"
            )

        # Verify that the named function still exists in the source.
        try:
            tree = ast.parse(source_file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            raise RegressionSelectionError(
                f"Cannot validate regression test {relative_path}: {exc}"
            ) from exc

        function_names = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        if test_name not in function_names:
            raise RegressionSelectionError(
                f"Regression test function no longer exists: "
                f"{relative_path}::{test_name}"
            )

        # Inventory IDs append a source line for traceability.
        if isinstance(test_id, str) and "@" in test_id:
            recorded_name = test_id.split("::", 1)[-1].split("@", 1)[0]
            if recorded_name != test_name:
                raise RegressionSelectionError(
                    f"Inventory test ID mismatch: {test_id}"
                )

        selected.append({
            "node_id": f"{relative_path}::{test_name}",
            "source_path": relative_path,
            "test_name": test_name,
            "relevance_score": score,
            "matched_symbols": sorted(set(matched_symbols)),
        })

    selected.sort(
        key=lambda item: (
            -item["relevance_score"],
            item["source_path"],
            item["test_name"],
        )
    )

    selected = selected[:max_tests]

    if not selected:
        raise RegressionSelectionError(
            "No existing regression tests could be linked to this candidate. "
            "The candidate cannot be packaged safely."
        )

    regression_files = {}

    for item in selected:
        relative = item["source_path"].removeprefix("tests/")
        source = repository / item["source_path"]
        regression_files[relative] = source.read_text(encoding="utf-8")

    # Preserve parent conftest files because selected tests may depend on
    # repository fixtures and plugins defined there.
    support_files = {}

    for item in selected:
        test_relative = PurePosixPath(item["source_path"])
        parent = test_relative.parent

        directories = []
        current = parent

        while current != PurePosixPath("tests"):
            directories.append(current)
            current = current.parent

        directories.append(PurePosixPath("tests"))

        for directory in directories:
            conftest = directory / "conftest.py"
            absolute = repository / conftest

            if absolute.is_file():
                key = conftest.relative_to("tests").as_posix()
                support_files[key] = absolute.read_text(encoding="utf-8")

    return {
        "node_ids": [item["node_id"] for item in selected],
        "regression_tests": regression_files,
        "support_files": support_files,
        "selected_tests": selected,
        "selection_method": "static_symbol_reference_relevance",
        "coverage_claim": False,
    }