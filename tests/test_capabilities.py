"""Tests for capability inventory and static test evidence."""

import pytest

from specmill.adapters.python import PythonRepositoryAdapter
from specmill.capabilities import (
    CapabilityAnalysisError,
    CapabilityAnalyzer,
    build_capability_inventory,
)


def create_capability_repository(tmp_path):
    """Create a Python repository with source symbols and tests."""

    repo = tmp_path / "demo-project"
    package = repo / "src" / "demo"
    tests = repo / "tests"

    package.mkdir(parents=True)
    tests.mkdir()

    (package / "__init__.py").write_text(
        """
from .core import Calculator as Calculator
from .core import Calculator as PublicCalculator
from .core import calculate as calculate
""",
        encoding="utf-8",
    )

    (package / "core.py").write_text(
        """
class Calculator:
    \"\"\"Performs calculations.\"\"\"

    def add(self, a: int, b: int) -> int:
        \"\"\"Add two numbers.\"\"\"
        return a + b


def calculate(a, b):
    return a + b
""",
        encoding="utf-8",
    )

    (tests / "test_core.py").write_text(
        """
from demo import Calculator, calculate
import demo.core as core


def test_calculator():
    calculator = Calculator()
    assert calculator.add(1, 2) == 3
    assert calculate(1, 2) == 3


def test_module_reference():
    assert core.calculate(2, 3) == 5
""",
        encoding="utf-8",
    )

    return repo


def analyse_repository(repo):
    """Return a capability inventory for the test repository."""

    analysis = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    return build_capability_inventory(analysis)


def test_builds_capability_inventory(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    assert inventory.package_name == "demo"
    assert inventory.summary["modules"] == 2
    assert inventory.summary["classes"] == 1
    assert inventory.summary["methods"] == 1
    assert inventory.summary["functions"] == 1

    assert inventory.summary["test_cases"] == 2


def test_identifies_public_and_internal_symbols(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    calculator = next(
        symbol for symbol in inventory.symbols
        if symbol["qualified_name"] == "demo.core.Calculator"
    )

    add_method = next(
        symbol for symbol in inventory.symbols
        if symbol["qualified_name"] == "demo.core.Calculator.add"
    )

    calculate = next(
        symbol for symbol in inventory.symbols
        if symbol["qualified_name"] == "demo.core.calculate"
    )

    assert calculator["kind"] == "class"
    assert calculator["exported"] is True
    assert calculator["visibility"] == "public"

    assert add_method["kind"] == "method"
    assert add_method["visibility"] == "public"
    assert add_method["exported"] is False

    assert calculate["kind"] == "function"
    assert calculate["exported"] is True


def test_links_tests_to_imported_symbols_and_methods(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    referenced_names = {
        link["qualified_name"]
        for link in inventory.evidence_links
    }

    assert "demo.core.Calculator" in referenced_names
    assert "demo.core.Calculator.add" in referenced_names
    assert "demo.core.calculate" in referenced_names


def test_resolves_module_alias_references(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    module_reference = next(
        link for link in inventory.evidence_links
        if link["qualified_name"] == "demo.core.calculate"
        and link["reference_kind"] == "module_attribute"
    )

    assert module_reference["evidence_type"] == (
        "static_source_reference"
    )
    assert module_reference["coverage_claim"] is False


def test_records_static_test_evidence_without_claiming_coverage(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    calculate = next(
        symbol for symbol in inventory.symbols
        if symbol["qualified_name"] == "demo.core.calculate"
    )

    assert calculate["static_test_references"] is True

    assert all(
        link["coverage_claim"] is False
        for link in inventory.evidence_links
    )

    assert inventory.summary["static_evidence_links"] > 0


def test_test_records_include_source_locations(tmp_path):
    repo = create_capability_repository(tmp_path)
    inventory = analyse_repository(repo)

    test = next(
        item for item in inventory.tests
        if item["test_name"] == "test_calculator"
    )

    assert test["source_path"] == "tests/test_core.py"
    assert test["line"] > 0
    assert test["end_line"] >= test["line"]
    assert len(test["referenced_symbols"]) > 0


def test_rejects_invalid_analysis_input():
    with pytest.raises(
        CapabilityAnalysisError,
        match="RepositoryAnalysis object",
    ):
        build_capability_inventory({"invalid": True})


def test_resolves_module_level_public_api_reexports(tmp_path):
    repo = create_capability_repository(tmp_path)
    package_init = repo / "src" / "demo" / "__init__.py"
    package_init.write_text(
        """
from .core import Calculator as Calculator
from .core import Calculator as PublicCalculator
from .core import calculate as calculate
""",
        encoding="utf-8",
    )

    test_file = repo / "tests" / "test_public_api.py"
    test_file.write_text(
        """
import demo as public_api
from demo import PublicCalculator as RenamedCalculator


def test_public_api_aliases():
    calculator = public_api.PublicCalculator()
    renamed_calculator = RenamedCalculator()
    assert calculator.add(1, 2) == 3
    assert renamed_calculator.add(2, 3) == 5
    assert public_api.calculate(3, 4) == 7
""",
        encoding="utf-8",
    )

    inventory = analyse_repository(repo)
    test = next(
        item for item in inventory.tests
        if item["test_name"] == "test_public_api_aliases"
    )
    referenced = {
        item["qualified_name"]
        for item in test["referenced_symbols"]
    }

    assert "demo.core.Calculator" in referenced
    assert "demo.core.Calculator.add" in referenced
    assert "demo.core.calculate" in referenced
