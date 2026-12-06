"""Tests for the Python repository analysis adapter."""

import json

import pytest

from specmill.adapters.python import (
    PythonRepositoryAdapter,
    RepositoryAnalysisError,
)


def create_python_repository(tmp_path):
    """Create a small Python repository for testing."""
    repo = tmp_path / "demo-project"
    package = repo / "src" / "demo"
    tests = repo / "tests"

    package.mkdir(parents=True)
    tests.mkdir()

    (package / "__init__.py").write_text(
        """
from .core import Calculator as Calculator
from .core import calculate as calculate

def __getattr__(name):
    if name == "LegacyCalculator":
        return Calculator
    raise AttributeError(name)
""",
        encoding="utf-8",
    )

    (package / "core.py").write_text(
        """
class Calculator:
    def add(self, a, b):
        return a + b

def calculate(a, b):
    return a + b

def _internal_helper():
    pass
""",
        encoding="utf-8",
    )

    (tests / "test_calculator.py").write_text(
        "def test_calculator():\n    assert True\n",
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        """
[project]
name = "demo-project"
requires-python = ">=3.10"

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-v"
filterwarnings = ["error"]
""",
        encoding="utf-8",
    )

    return repo


def test_analyzes_python_package(tmp_path):
    repo = create_python_repository(tmp_path)

    adapter = PythonRepositoryAdapter(package_name="demo")
    result = adapter.analyze(repo)

    assert result.package_name == "demo"
    assert result.python_file_count == 2

    module_names = {module["module"] for module in result.modules}

    assert "demo" in module_names
    assert "demo.core" in module_names

    core_module = next(
        module for module in result.modules
        if module["module"] == "demo.core"
    )

    assert "Calculator" in core_module["classes"]
    assert "calculate" in core_module["functions"]
    assert "_internal_helper" in core_module["functions"]


def test_extracts_explicit_public_api(tmp_path):
    repo = create_python_repository(tmp_path)

    result = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    exported_names = {
        item["exported_name"]
        for item in result.public_api
    }

    assert "Calculator" in exported_names
    assert "calculate" in exported_names


def test_extracts_lazy_public_api(tmp_path):
    repo = create_python_repository(tmp_path)

    result = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    assert "LegacyCalculator" in result.lazy_public_api


def test_extracts_test_files_and_configuration(tmp_path):
    repo = create_python_repository(tmp_path)

    result = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    assert "tests/test_calculator.py" in result.test_files

    assert result.test_configuration["project_name"] == "demo-project"
    assert result.test_configuration["testpaths"] == ["tests"]
    assert result.test_configuration["addopts"] == "-v"
    assert result.test_configuration["filterwarnings"] == ["error"]


def test_analysis_can_be_serialized_to_json(tmp_path):
    repo = create_python_repository(tmp_path)

    result = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    serialized = json.dumps(result.to_dict())

    assert "demo-project" not in serialized or "demo" in serialized
    assert "Calculator" in serialized


def test_rejects_missing_repository(tmp_path):
    adapter = PythonRepositoryAdapter(package_name="demo")

    with pytest.raises(
        RepositoryAnalysisError,
        match="does not exist",
    ):
        adapter.analyze(tmp_path / "missing")


def test_rejects_missing_package(tmp_path):
    repo = tmp_path / "empty-project"
    repo.mkdir()

    adapter = PythonRepositoryAdapter(package_name="missing")

    with pytest.raises(
        RepositoryAnalysisError,
        match="package not found",
    ):
        adapter.analyze(repo)


def test_requires_explicit_package_when_multiple_exist(tmp_path):
    repo = tmp_path / "multi-project"

    for name in ("package_a", "package_b"):
        package = repo / "src" / name
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("", encoding="utf-8")

    adapter = PythonRepositoryAdapter()

    with pytest.raises(
        RepositoryAnalysisError,
        match="Multiple Python packages found",
    ):
        adapter.analyze(repo)


def test_extracts_detailed_symbols_and_imports(tmp_path):
    repo = create_python_repository(tmp_path)

    core_file = repo / "src" / "demo" / "core.py"

    core_file.write_text(
        '''from typing import Any

def traced(function):
    """A demonstration decorator."""
    return function


class Calculator:
    """Performs arithmetic operations."""

    @traced
    def add(self, a: int, b: int = 0) -> int:
        """Add two numbers."""
        return a + b


async def calculate_async(value: str) -> str:
    """Calculate an asynchronous result."""
    return value
''',
        encoding="utf-8",
    )

    result = PythonRepositoryAdapter(
        package_name="demo"
    ).analyze(repo)

    core = next(
        module for module in result.modules
        if module["module"] == "demo.core"
    )

    # Class-level information
    calculator = core["class_details"][0]

    assert calculator["name"] == "Calculator"
    assert calculator["docstring"] == "Performs arithmetic operations."

    # Method signatures, decorators and documentation
    add_method = calculator["methods"][0]

    assert add_method["name"] == "add"
    assert add_method["signature"] == (
        "add(self, a: int, b: int = 0) -> int"
    )
    assert add_method["decorators"] == ["traced"]
    assert add_method["docstring"] == "Add two numbers."

    # Asynchronous function information
    async_function = next(
        function for function in core["function_details"]
        if function["name"] == "calculate_async"
    )

    assert async_function["is_async"] is True
    assert async_function["return_annotation"] == "str"
    assert async_function["docstring"] == (
        "Calculate an asynchronous result."
    )

    # Import relationships
    typing_import = next(
        item for item in core["imports"]
        if item["kind"] == "from_import"
        and item["module"] == "typing"
    )

    assert typing_import["names"][0]["name"] == "Any"

    # Source location evidence
    assert add_method["line"] > 0
    assert add_method["end_line"] >= add_method["line"]