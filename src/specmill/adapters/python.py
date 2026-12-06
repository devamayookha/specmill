"""Static analysis adapter for Python repositories."""

import ast

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 compatibility
    import tomli as tomllib

from dataclasses import asdict, dataclass
from pathlib import Path


class RepositoryAnalysisError(Exception):
    """Raised when repository analysis cannot be completed."""


@dataclass(frozen=True)
class ModuleInfo:
    """Information extracted from a Python source module."""

    path: str
    module: str
    classes: list[str]
    functions: list[str]
    class_details: list[dict]
    function_details: list[dict]
    imports: list[dict]
    constants: list[dict]


@dataclass(frozen=True)
class RepositoryAnalysis:
    """Structured summary of an analysed Python repository."""

    repository_root: str
    package_root: str
    package_name: str
    python_file_count: int
    modules: list[dict]
    public_api: list[dict]
    lazy_public_api: list[str]
    test_files: list[str]
    test_configuration: dict

    def to_dict(self) -> dict:
        """Convert the analysis into JSON-compatible data."""
        return asdict(self)


class PythonRepositoryAdapter:
    """Analyse Python package structure and public API without importing it."""

    def __init__(self, package_name: str | None = None):
        self.package_name = package_name

    def _find_package_root(self, repository_root: Path) -> Path:
        """Locate the Python package inside the repository."""

        source_root = repository_root / "src"
        search_root = (
            source_root if source_root.is_dir() else repository_root
        )

        if self.package_name:
            candidate = search_root / self.package_name

            if candidate.is_dir() and (
                candidate / "__init__.py"
            ).is_file():
                return candidate

            raise RepositoryAnalysisError(
                f"Python package not found: {self.package_name}"
            )

        candidates = sorted(
            path
            for path in search_root.iterdir()
            if path.is_dir()
            and (path / "__init__.py").is_file()
            and path.name != "__pycache__"
        )

        if len(candidates) == 1:
            return candidates[0]

        if not candidates:
            raise RepositoryAnalysisError(
                f"No Python package found under {search_root}"
            )

        raise RepositoryAnalysisError(
            "Multiple Python packages found. Specify package_name explicitly."
        )

    def _read_test_configuration(
        self,
        repository_root: Path,
    ) -> dict:
        """Extract relevant pytest settings from pyproject.toml."""

        config_path = repository_root / "pyproject.toml"

        if not config_path.is_file():
            return {}

        try:
            with config_path.open("rb") as config_file:
                config = tomllib.load(config_file)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise RepositoryAnalysisError(
                f"Could not read pyproject.toml: {exc}"
            ) from exc

        project = config.get("project", {})
        pytest_config = (
            config.get("tool", {})
            .get("pytest", {})
            .get("ini_options", {})
        )

        return {
            "project_name": project.get("name"),
            "python_requirement": project.get("requires-python"),
            "testpaths": pytest_config.get("testpaths", []),
            "addopts": pytest_config.get("addopts", ""),
            "filterwarnings": pytest_config.get(
                "filterwarnings", []
            ),
        }

    @staticmethod
    def _source_text(node: ast.AST | None) -> str | None:
        """Convert an AST expression into readable source text."""
        if node is None:
            return None

        return ast.unparse(node)

    def _format_signature(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> str:
        """Reconstruct a readable function signature from its AST."""

        args = node.args
        positional = list(args.posonlyargs) + list(args.args)
        defaults = [None] * (
            len(positional) - len(args.defaults)
        ) + list(args.defaults)

        parameters = []

        for index, (argument, default) in enumerate(
            zip(positional, defaults)
        ):
            parameter = argument.arg

            if argument.annotation:
                parameter += (
                    f": {self._source_text(argument.annotation)}"
                )

            if default is not None:
                parameter += (
                    f" = {self._source_text(default)}"
                )

            parameters.append(parameter)

            if (
                args.posonlyargs
                and index + 1 == len(args.posonlyargs)
            ):
                parameters.append("/")

        if args.vararg:
            parameter = f"*{args.vararg.arg}"

            if args.vararg.annotation:
                parameter += (
                    f": {self._source_text(args.vararg.annotation)}"
                )

            parameters.append(parameter)

        elif args.kwonlyargs:
            parameters.append("*")

        for argument, default in zip(
            args.kwonlyargs,
            args.kw_defaults,
        ):
            parameter = argument.arg

            if argument.annotation:
                parameter += (
                    f": {self._source_text(argument.annotation)}"
                )

            if default is not None:
                parameter += (
                    f" = {self._source_text(default)}"
                )

            parameters.append(parameter)

        if args.kwarg:
            parameter = f"**{args.kwarg.arg}"

            if args.kwarg.annotation:
                parameter += (
                    f": {self._source_text(args.kwarg.annotation)}"
                )

            parameters.append(parameter)

        signature = f"{node.name}({', '.join(parameters)})"

        if node.returns:
            signature += (
                f" -> {self._source_text(node.returns)}"
            )

        return signature

    def _function_details(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> dict:
        """Extract detailed information about a function or method."""

        return {
            "name": node.name,
            "signature": self._format_signature(node),
            "is_async": isinstance(node, ast.AsyncFunctionDef),
            "return_annotation": self._source_text(node.returns),
            "decorators": [
                self._source_text(decorator)
                for decorator in node.decorator_list
            ],
            "docstring": ast.get_docstring(node),
            "line": node.lineno,
            "end_line": node.end_lineno,
        }

    def _class_details(self, node: ast.ClassDef) -> dict:
        """Extract class information and its directly declared methods."""

        methods = [
            self._function_details(child)
            for child in node.body
            if isinstance(
                child,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
        ]

        return {
            "name": node.name,
            "bases": [
                self._source_text(base)
                for base in node.bases
            ],
            "decorators": [
                self._source_text(decorator)
                for decorator in node.decorator_list
            ],
            "docstring": ast.get_docstring(node),
            "line": node.lineno,
            "end_line": node.end_lineno,
            "methods": methods,
        }

    def _extract_imports(self, tree: ast.Module) -> list[dict]:
        """Extract import statements and their source locations."""

        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append({
                        "kind": "import",
                        "module": alias.name,
                        "name": alias.name,
                        "alias": alias.asname,
                        "level": 0,
                        "line": node.lineno,
                    })

            elif isinstance(node, ast.ImportFrom):
                imports.append({
                    "kind": "from_import",
                    "module": node.module,
                    "names": [
                        {
                            "name": alias.name,
                            "alias": alias.asname,
                        }
                        for alias in node.names
                    ],
                    "level": node.level,
                    "line": node.lineno,
                })

        return sorted(
            imports,
            key=lambda item: item["line"],
        )

    def _extract_module_info(
        self,
        file_path: Path,
        package_root: Path,
    ) -> ModuleInfo:
        """Extract symbols and relationships using Python AST."""

        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(file_path))
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            raise RepositoryAnalysisError(
                f"Could not analyse {file_path}: {exc}"
            ) from exc

        relative_path = file_path.relative_to(package_root)
        parts = list(relative_path.with_suffix("").parts)

        if parts[-1] == "__init__":
            parts.pop()

        module_parts = [package_root.name, *parts]
        module_name = ".".join(module_parts)

        class_nodes = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        ]

        function_nodes = [
            node
            for node in tree.body
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
        ]

        constant_details = []

        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets = node.targets
                value = node.value
                annotation = None

            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
                value = node.value
                annotation = self._source_text(node.annotation)

            else:
                continue

            for target in targets:
                if not isinstance(target, ast.Name):
                    continue

                # Record uppercase module-level constants only.
                if not target.id.isupper():
                    continue

                value_text = self._source_text(value)

                constant_details.append({
                    "name": target.id,
                    "annotation": annotation,
                    "value_preview": (
                        value_text[:200]
                        if value_text is not None
                        else None
                    ),
                    "line": node.lineno,
                    "end_line": node.end_lineno,
                })

        return ModuleInfo(
            path=file_path.relative_to(
                package_root.parent
            ).as_posix(),
            module=module_name,
            classes=[node.name for node in class_nodes],
            functions=[node.name for node in function_nodes],
            class_details=[
                self._class_details(node)
                for node in class_nodes
            ],
            function_details=[
                self._function_details(node)
                for node in function_nodes
            ],
            imports=self._extract_imports(tree),
            constants=constant_details,
        )

    def _extract_public_api(
        self,
        package_root: Path,
    ) -> tuple[list[dict], list[str]]:
        """Identify explicitly re-exported and lazily exposed API names."""

        init_file = package_root / "__init__.py"

        if not init_file.is_file():
            return [], []

        try:
            tree = ast.parse(
                init_file.read_text(encoding="utf-8"),
                filename=str(init_file),
            )
        except (OSError, SyntaxError, UnicodeDecodeError) as exc:
            raise RepositoryAnalysisError(
                f"Could not analyse package exports: {exc}"
            ) from exc

        public_api = []

        for node in tree.body:
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.module == "__future__":
                continue

            for alias in node.names:
                exported_name = alias.asname or alias.name

                if not exported_name.startswith("_"):
                    public_api.append({
                        "module": node.module,
                        "symbol": alias.name,
                        "exported_name": exported_name,
                    })

        lazy_names = []

        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue

            if node.name != "__getattr__":
                continue

            for child in ast.walk(node):
                if not isinstance(child, ast.Compare):
                    continue

                if not (
                    isinstance(child.left, ast.Name)
                    and child.left.id == "name"
                ):
                    continue

                for comparator in child.comparators:
                    if (
                        isinstance(comparator, ast.Constant)
                        and isinstance(comparator.value, str)
                    ):
                        lazy_names.append(comparator.value)

        return (
            sorted(
                public_api,
                key=lambda item: item["exported_name"],
            ),
            sorted(set(lazy_names)),
        )

    def analyze(
        self,
        repository_path: str | Path,
    ) -> RepositoryAnalysis:
        """Analyse a Python repository without importing its package."""

        repository_root = Path(
            repository_path
        ).expanduser().resolve()

        if not repository_root.is_dir():
            raise RepositoryAnalysisError(
                f"Repository directory does not exist: {repository_root}"
            )

        package_root = self._find_package_root(repository_root)

        source_files = sorted(
            path
            for path in package_root.rglob("*.py")
            if "__pycache__" not in path.parts
        )

        modules = [
            asdict(
                self._extract_module_info(
                    path,
                    package_root,
                )
            )
            for path in source_files
        ]

        public_api, lazy_public_api = (
            self._extract_public_api(package_root)
        )

        tests_root = repository_root / "tests"
        test_files = []

        if tests_root.is_dir():
            test_files = sorted(
                path.relative_to(repository_root).as_posix()
                for path in tests_root.rglob("*.py")
                if (
                    path.name.startswith("test_")
                    or path.name.endswith("_test.py")
                )
            )

        return RepositoryAnalysis(
            repository_root=str(repository_root),
            package_root=str(package_root),
            package_name=package_root.name,
            python_file_count=len(source_files),
            modules=modules,
            public_api=public_api,
            lazy_public_api=lazy_public_api,
            test_files=test_files,
            test_configuration=self._read_test_configuration(
                repository_root
            ),
        )
