"""Capability inventory and static test-evidence mapping."""

import ast

from dataclasses import asdict, dataclass
from pathlib import Path

from specmill.adapters.python import (
    RepositoryAnalysis,
    RepositoryAnalysisError,
)


class CapabilityAnalysisError(Exception):
    """Raised when capability inventory generation fails."""


@dataclass(frozen=True)
class CapabilityInventory:
    """Structured inventory of repository symbols and test evidence."""

    repository_root: str
    package_name: str
    symbols: list[dict]
    tests: list[dict]
    evidence_links: list[dict]
    summary: dict

    def to_dict(self) -> dict:
        """Convert the inventory into JSON-compatible data."""
        return asdict(self)


class CapabilityAnalyzer:
    """Connect repository source symbols with static test references."""

    def __init__(self, analysis: RepositoryAnalysis):
        self.analysis = analysis
        self.package_name = analysis.package_name

        self.symbols = []
        self.symbol_index = {}
        self.exported_names = set()
        self.public_api_aliases = {}

        self._build_export_index()
        self._build_symbol_inventory()
        self._build_public_api_alias_index()

    def _build_export_index(self) -> None:
        """Identify explicitly exported public API symbols."""

        for item in self.analysis.public_api:
            module = item.get("module") or ""
            symbol = item["symbol"]

            qualified_name = self.package_name

            if module:
                qualified_name += f".{module}"

            qualified_name += f".{symbol}"

            self.exported_names.add(qualified_name)

    def _build_public_api_alias_index(self) -> None:
        """Map package-level public exports to their implementation symbols."""

        for item in self.analysis.public_api:
            exported_name = item.get("exported_name")
            symbol_name = item.get("symbol")

            if not (
                isinstance(exported_name, str)
                and exported_name
                and isinstance(symbol_name, str)
                and symbol_name
            ):
                continue

            module = item.get("module") or ""
            target = self.package_name

            if module:
                target += f".{module}"

            target += f".{symbol_name}"
            exported = f"{self.package_name}.{exported_name}"

            # Only create aliases to symbols that exist in this inventory.
            if exported != target and target in self.symbol_index:
                self.public_api_aliases[exported] = target

    def _canonicalize_qualified_name(self, qualified_name: str) -> str:
        """Resolve public re-export names to their defining symbol paths."""

        current = qualified_name
        visited = set()

        while current not in visited:
            visited.add(current)

            matches = [
                alias
                for alias in self.public_api_aliases
                if (
                    current == alias
                    or current.startswith(f"{alias}.")
                )
            ]

            if not matches:
                break

            # Prefer the most specific exported name for nested API paths.
            alias = max(matches, key=len)
            replacement = (
                self.public_api_aliases[alias]
                + current[len(alias):]
            )

            if replacement in visited:
                return qualified_name

            current = replacement

        return current

    def _register_symbol(self, symbol: dict) -> None:
        """Add a symbol and index it by its qualified name."""

        self.symbols.append(symbol)

        qualified_name = symbol["qualified_name"]

        self.symbol_index.setdefault(
            qualified_name,
            [],
        ).append(symbol)
    def _qualify_module(self, module_name: str) -> str:
            """Return a fully qualified package module name."""
            if module_name == self.package_name:
                return module_name
            if module_name.startswith(f"{self.package_name}."):
                return module_name
            if module_name:
                return f"{self.package_name}.{module_name}"
            return self.package_name

    def _build_symbol_inventory(self) -> None:
        """Extract modules, classes, methods and functions."""
        for module in self.analysis.modules:
            module_name = module["module"]
            module_path = module["path"]
            qualified_module = self._qualify_module(module_name)
            module_is_internal = any(
                part.startswith("_")
                for part in qualified_module.split(".")
    )


            self._register_symbol({
                "symbol_id": f"module:{qualified_module}",
                "qualified_name": qualified_module,
                "name": module_name or self.package_name,
                "kind": "module",
                "source_path": module_path,
                "line": 1,
                "end_line": None,
                "visibility": (
                    "internal" if module_is_internal else "public"
               ),
                "exported": False,
                "signature": None,
                "docstring": None,
                "bases": [],
                "decorators": [],
                "parent_class": None,
            })

            for class_info in module["class_details"]:
                class_name = class_info["name"]
                class_qualified_name = (
                    f"{qualified_module}.{class_name}"
                )

                self._register_symbol({
                    "symbol_id": (
                        f"class:{class_qualified_name}:"
                        f"{class_info['line']}"
                    ),
                    "qualified_name": class_qualified_name,
                    "name": class_name,
                    "kind": "class",
                    "source_path": module_path,
                    "line": class_info["line"],
                    "end_line": class_info["end_line"],
                    "visibility": (
                        "internal"
                        if module_is_internal or class_name.startswith("_")
                        else "public"
                    ),
                    "exported": (
                        class_qualified_name in self.exported_names
                    ),
                    "signature": None,
                    "docstring": class_info["docstring"],
                    "bases": class_info["bases"],
                    "decorators": class_info["decorators"],
                    "parent_class": None,
                })

                for method in class_info["methods"]:
                    method_name = method["name"]
                    method_qualified_name = (
                        f"{class_qualified_name}.{method_name}"
                    )

                    self._register_symbol({
                        "symbol_id": (
                            f"method:{method_qualified_name}:"
                            f"{method['line']}"
                        ),
                        "qualified_name": method_qualified_name,
                        "name": method_name,
                        "kind": "method",
                        "source_path": module_path,
                        "line": method["line"],
                        "end_line": method["end_line"],
                        "visibility": (
                            "internal"
                            if (
                               module_is_internal
                               or class_name.startswith("_")
                               or method_name.startswith("_")
                            )
                            else "public"
                        ),
                        "exported": False,
                        "signature": method["signature"],
                        "docstring": method["docstring"],
                        "bases": [],
                        "decorators": method["decorators"],
                        "parent_class": class_qualified_name,
                    })

            for function in module["function_details"]:
                function_name = function["name"]
                function_qualified_name = (
                    f"{qualified_module}.{function_name}"
                )

                self._register_symbol({
                    "symbol_id": (
                        f"function:{function_qualified_name}:"
                        f"{function['line']}"
                    ),
                    "qualified_name": function_qualified_name,
                    "name": function_name,
                    "kind": "function",
                    "source_path": module_path,
                    "line": function["line"],
                    "end_line": function["end_line"],
                    "visibility": (
                        "internal"
                        if module_is_internal or function_name.startswith("_")
                        else "public"
                   ),
                    "exported": (
                        function_qualified_name in self.exported_names
                    ),
                    "signature": function["signature"],
                    "docstring": function["docstring"],
                    "bases": [],
                    "decorators": function["decorators"],
                    "parent_class": None,
                })

    @staticmethod
    def _attribute_chain(node: ast.AST) -> list[str]:
        """Convert an attribute expression into its name components."""

        parts = []

        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value

        if isinstance(node, ast.Name):
            return [node.id, *reversed(parts)]

        return []

    def _resolve_expression(
        self,
        node: ast.AST,
        symbol_aliases: dict[str, str],
        module_aliases: dict[str, str],
        variable_types: dict[str, str],
    ) -> tuple[str | None, str | None]:
        """
        Resolve a static reference to a repository symbol.

        Returns the qualified name and the inference method.
        """

        if isinstance(node, ast.Name):
            if node.id in symbol_aliases:
                return (
                    self._canonicalize_qualified_name(
                        symbol_aliases[node.id]
                    ),
                    "imported_symbol",
                )

            if node.id in variable_types:
                return (
                    self._canonicalize_qualified_name(
                        variable_types[node.id]
                    ),
                    "inferred_instance",
                )

            return None, None

        parts = self._attribute_chain(node)

        if len(parts) < 2:
            return None, None

        root = parts[0]
        remaining = parts[1:]

        if root in module_aliases:
            qualified_name = ".".join(
                [module_aliases[root], *remaining]
            )
            return (
                self._canonicalize_qualified_name(qualified_name),
                "module_attribute",
            )

        if root in symbol_aliases:
            qualified_name = ".".join(
                [symbol_aliases[root], *remaining]
            )
            return (
                self._canonicalize_qualified_name(qualified_name),
                "symbol_attribute",
            )

        if root in variable_types:
            qualified_name = ".".join(
                [variable_types[root], *remaining]
            )
            return (
                self._canonicalize_qualified_name(qualified_name),
                "inferred_instance",
            )

        return None, None

    def _collect_import_aliases(
        self,
        tree: ast.Module,
    ) -> tuple[dict[str, str], dict[str, str]]:
        """Build import aliases for the target package."""

        symbol_aliases = {}
        module_aliases = {}

        for node in ast.walk(tree):

            if isinstance(node, ast.ImportFrom):
                imported_module = node.module or ""

                if not (
                    imported_module == self.package_name
                    or imported_module.startswith(
                        f"{self.package_name}."
                    )
                ):
                    continue

                for alias in node.names:
                    local_name = alias.asname or alias.name

                    if alias.name == "*":
                        continue

                    if imported_module == self.package_name:
                        export = next(
                            (
                                item
                                for item in self.analysis.public_api
                                if (
                                    item["exported_name"] == alias.name
                                )
                            ),
                            None,
                        )

                        if export:
                            target_module = export.get("module") or ""
                            target = self.package_name

                            if target_module:
                                target += f".{target_module}"

                            target += f".{export['symbol']}"
                            symbol_aliases[local_name] = (
                                self._canonicalize_qualified_name(target)
                            )
                            continue

                    if alias.name and alias.name.isidentifier():
                        possible_module = (
                            f"{imported_module}.{alias.name}"
                        )

                        if possible_module.startswith(
                            f"{self.package_name}."
                        ):
                            module_aliases[local_name] = possible_module

                    symbol_aliases[local_name] = (
                        f"{imported_module}.{alias.name}"
                    )

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if not (
                        alias.name == self.package_name
                        or alias.name.startswith(
                            f"{self.package_name}."
                        )
                    ):
                        continue

                    if alias.asname:
                        module_aliases[alias.asname] = alias.name
                    else:
                        root = alias.name.split(".")[0]
                        module_aliases[root] = root

        return symbol_aliases, module_aliases

    def _build_variable_types(
        self,
        test_node: ast.FunctionDef | ast.AsyncFunctionDef,
        symbol_aliases: dict[str, str],
        module_aliases: dict[str, str],
    ) -> dict[str, str]:
        """Infer simple variable-to-class relationships."""

        variable_types = {}

        for node in ast.walk(test_node):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue

            value = node.value

            if not isinstance(value, ast.Call):
                continue

            resolved, _ = self._resolve_expression(
                value.func,
                symbol_aliases,
                module_aliases,
                variable_types,
            )

            if not resolved or resolved not in self.symbol_index:
                continue

            is_class = any(
                symbol["kind"] == "class"
                for symbol in self.symbol_index[resolved]
            )

            if not is_class:
                continue

            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
            )

            for target in targets:
                if isinstance(target, ast.Name):
                    variable_types[target.id] = resolved

        return variable_types

    def _analyse_test_file(
        self,
        test_path: Path,
        repository_root: Path,
    ) -> list[dict]:
        """Extract test cases and their statically identified references."""

        try:
            tree = ast.parse(
                test_path.read_text(encoding="utf-8"),
                filename=str(test_path),
            )
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            raise CapabilityAnalysisError(
                f"Could not analyse test file {test_path}: {exc}"
            ) from exc

        symbol_aliases, module_aliases = (
            self._collect_import_aliases(tree)
        )

        test_records = []

        relative_path = test_path.relative_to(
            repository_root
        ).as_posix()

        for node in ast.walk(tree):
            if not isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                continue

            if not node.name.startswith("test_"):
                continue

            variable_types = self._build_variable_types(
                node,
                symbol_aliases,
                module_aliases,
            )

            references = {}

            for child in ast.walk(node):
                if not isinstance(
                    child,
                    (ast.Name, ast.Attribute),
                ):
                    continue

                qualified_name, reference_kind = (
                    self._resolve_expression(
                        child,
                        symbol_aliases,
                        module_aliases,
                        variable_types,
                    )
                )

                if not qualified_name:
                    continue

                matching_symbols = self.symbol_index.get(
                    qualified_name,
                    [],
                )

                for symbol in matching_symbols:
                    references[symbol["symbol_id"]] = {
                        "symbol_id": symbol["symbol_id"],
                        "qualified_name": qualified_name,
                        "reference_kind": reference_kind,
                    }

            test_id = (
                f"{relative_path}::{node.name}@{node.lineno}"
            )

            test_records.append({
                "test_id": test_id,
                "test_name": node.name,
                "source_path": relative_path,
                "line": node.lineno,
                "end_line": node.end_lineno,
                "referenced_symbols": sorted(
                    references.values(),
                    key=lambda item: item["qualified_name"],
                ),
            })

        return test_records

    def analyze(self) -> CapabilityInventory:
        """Build the capability inventory and static test evidence map."""

        repository_root = Path(
            self.analysis.repository_root
        ).resolve()

        tests_root = repository_root / "tests"

        tests = []

        if tests_root.is_dir():
            test_files = sorted(
                path
                for path in tests_root.rglob("*.py")
                if (
                    path.name.startswith("test_")
                    or path.name.endswith("_test.py")
                )
            )

            for test_path in test_files:
                tests.extend(
                    self._analyse_test_file(
                        test_path,
                        repository_root,
                    )
                )

        evidence_links = []

        for test in tests:
            for reference in test["referenced_symbols"]:
                evidence_links.append({
                    "test_id": test["test_id"],
                    "symbol_id": reference["symbol_id"],
                    "qualified_name": reference["qualified_name"],
                    "reference_kind": reference["reference_kind"],
                    "evidence_type": "static_source_reference",
                    "coverage_claim": False,
                })

        referenced_symbol_ids = {
            link["symbol_id"]
            for link in evidence_links
        }

        for symbol in self.symbols:
            symbol["static_test_references"] = (
                symbol["symbol_id"] in referenced_symbol_ids
            )

        summary = {
            "total_symbols": len(self.symbols),
            "modules": sum(
                item["kind"] == "module"
                for item in self.symbols
            ),
            "classes": sum(
                item["kind"] == "class"
                for item in self.symbols
            ),
            "methods": sum(
                item["kind"] == "method"
                for item in self.symbols
            ),
            "functions": sum(
                item["kind"] == "function"
                for item in self.symbols
            ),
            "public_symbols": sum(
                item["visibility"] == "public"
                for item in self.symbols
            ),
            "internal_symbols": sum(
                item["visibility"] == "internal"
                for item in self.symbols
            ),
            "exported_symbols": sum(
                item["exported"]
                for item in self.symbols
            ),
            "test_cases": len(tests),
            "static_evidence_links": len(evidence_links),
            "symbols_with_static_test_references": len(
                referenced_symbol_ids
            ),
            "symbols_without_static_test_references": (
                len(self.symbols) - len(referenced_symbol_ids)
            ),
        }

        return CapabilityInventory(
            repository_root=str(repository_root),
            package_name=self.package_name,
            symbols=self.symbols,
            tests=tests,
            evidence_links=evidence_links,
            summary=summary,
        )


def build_capability_inventory(
    analysis: RepositoryAnalysis,
) -> CapabilityInventory:
    """Convenience function for building a capability inventory."""

    if not isinstance(analysis, RepositoryAnalysis):
        raise CapabilityAnalysisError(
            "Expected a RepositoryAnalysis object."
        )

    return CapabilityAnalyzer(analysis).analyze()