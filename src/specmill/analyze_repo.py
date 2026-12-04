#!/usr/bin/env python3
"""
analyze_repo.py - SpecMill stage 1: repository analyzer.

What it does
    Scans ANY software repository (Python gets deep analysis, other languages
    get lightweight analysis) and writes an evidence-friendly report that later
    pipeline stages use to propose feature-development tasks. It reports WHERE
    in the codebase work could happen ("candidate implementation areas"); it
    does NOT propose features, and its test links are heuristics, not coverage.

      * languages, size, manifests, libraries, README summary
      * test files, test framework guess, suggested test command
      * entry points and the internal import graph (fan-in / fan-out)
      * which source modules have related tests (regression safety), found by
        file name, imports AND by which public symbols a test file uses
      * a scored list of "candidate areas" + a DIVERSE shortlist
        (one pick per area of the codebase first). This only spreads where in
        the code exploration happens; it does NOT make tasks behaviourally
        distinct - that must be verified later at the feature level.

    Definitions used in the report
      * test file         = a Python file pytest would collect by default
                            (test_*.py or *_test.py, or the repo's own
                            python_files setting); other languages use common
                            naming conventions.
      * test support file = any other .py file under a tests/ folder
                            (conftest.py, helpers, typing fixtures).
      * top-level function = a def directly in a module body; defs inside
                            module-level if/try/with blocks are counted
                            separately as "conditional".
      * root manifest     = manifest at the repository root; manifests in
                            sub-folders (e.g. examples/) are listed separately
                            and never drive library or test-command detection.

Why it fits the hackathon
      * Pure standard library -> runs anywhere, inside Docker/Harbor too.
      * Deterministic: same repo -> identical JSON (a repo fingerprint is
        included), which supports the "repeatable" judging criterion.
      * Writes logs/repo_analysis.json and logs/repo_analysis.md as evidence.

Usage (Windows PowerShell)
    py analyze_repo.py path\\to\\starter-repo
    py analyze_repo.py path\\to\\starter-repo --out logs --top 8
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ANALYZER_VERSION = "0.3.1"

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".tox", "dist", "build", ".idea", ".vscode",
    "target", ".next", "site-packages", ".eggs", "coverage", "htmlcov",
}
MAX_FILE_BYTES = 1_000_000

LANG_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".java": "Java", ".rs": "Rust", ".rb": "Ruby",
    ".php": "PHP", ".c": "C", ".h": "C", ".cpp": "C++", ".cs": "C#", ".kt": "Kotlin",
}

MANIFEST_NAMES = {
    "pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "tox.ini", "pytest.ini",
    "package.json", "go.mod", "Cargo.toml", "pom.xml", "build.gradle", "Makefile",
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
}

KNOWN_LIBS = [
    "flask", "django", "fastapi", "sqlalchemy", "click", "typer", "requests", "numpy",
    "pandas", "pydantic", "express", "react", "vue", "next", "jest", "mocha", "vitest",
    "pytest", "gin", "cobra", "tokio", "serde",
]

ENTRY_NAMES = {
    "main.py", "__main__.py", "app.py", "manage.py", "cli.py", "server.py", "run.py",
    "index.js", "main.js", "server.js", "app.js", "index.ts", "main.ts", "main.go",
    "Main.java", "main.rs",
}

PY_TEST_DEFAULTS = ["test_*.py", "*_test.py"]
TEST_DIR_RE = re.compile(r"(^|/)(tests?|__tests__)/")
OTHER_TEST_PATTERNS = [re.compile(p) for p in (
    r"[^/]*_test\.go$", r"[^/]*\.(test|spec)\.(js|jsx|ts|tsx)$",
    r"[^/]*Tests?\.java$", r"[^/]*Tests?\.cs$",
)]

# Files / folders that make poor feature targets.
CANDIDATE_EXCLUDE_NAMES = {"setup.py", "conftest.py", "__init__.py", "__main__.py"}
CANDIDATE_EXCLUDE_PARTS = {
    "docs", "doc", "migrations", "examples", "example", "scripts", "benchmarks",
    "vendor", "third_party",
}

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

DEF_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:public\s+|private\s+|static\s+)*"
    r"(?:function|class|func|fn|interface|struct|def)\s+\w+",
    re.M,
)


# --------------------------------------------------------------------------- #
# File walking helpers
# --------------------------------------------------------------------------- #
def iter_files(root: Path, exclude: set[Path]):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS and not d.endswith(".egg-info")
            and (Path(dirpath) / d).resolve() not in exclude
        )
        for name in sorted(filenames):
            p = Path(dirpath) / name
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield p


def classify_file(rel: str, lang: str, py_patterns: list[str]) -> str:
    """Return 'test', 'test_support' or 'source' (see module docstring)."""
    name = rel.rsplit("/", 1)[-1]
    if lang == "Python":
        if any(fnmatch.fnmatchcase(name, pat) for pat in py_patterns):
            return "test"
        return "test_support" if TEST_DIR_RE.search(rel) else "source"
    if TEST_DIR_RE.search(rel) or any(p.search(rel) for p in OTHER_TEST_PATTERNS):
        return "test"
    return "source"


def read_pytest_config(root: Path) -> dict | None:
    """[tool.pytest.ini_options] from the ROOT pyproject.toml, if any."""
    pp = root / "pyproject.toml"
    if not pp.is_file():
        return None

    try:
        import tomllib
    except ModuleNotFoundError:
        try:
            import tomli as tomllib
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "TOML parsing requires tomli on Python < 3.11. "
                "Install the project dependencies."
            ) from exc

    try:
        data = tomllib.loads(pp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    opts = data.get("tool", {}).get("pytest", {}).get("ini_options")
    if not isinstance(opts, dict):
        return None

    return {
        "testpaths": opts.get("testpaths"),
        "python_files": opts.get("python_files"),
    }
def count_loc(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip())


def group_of(rel: str) -> str:
    """Area of the codebase a file belongs to (used to force task diversity)."""
    parts = rel.split("/")[:-1]
    if parts and parts[0] in ("src", "lib") and len(parts) > 1:
        return parts[1]
    return parts[0] if parts else "(root)"


# --------------------------------------------------------------------------- #
# Python analysis (AST based)
# --------------------------------------------------------------------------- #
def is_main_guard(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    t = node.test
    return (
        isinstance(t, ast.Compare)
        and isinstance(t.left, ast.Name)
        and t.left.id == "__name__"
    )


def from_import_base(rel: str, node: ast.ImportFrom) -> str | None:
    """Dotted module an 'from X import ...' statement refers to (relative imports resolved)."""
    mod = node.module or ""
    if node.level:
        pkg = rel.split("/")[:-1]
        up = node.level - 1
        if up > len(pkg):
            return None
        return ".".join(pkg[: len(pkg) - up] + ([mod] if mod else []))
    return mod


def static_all(node: ast.AST) -> list[str]:
    """String entries of a literal __all__ assignment, else []."""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AugAssign):
        targets = [node.target]
    else:
        return []
    if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets) and isinstance(
        node.value, (ast.List, ast.Tuple)
    ):
        return [
            e.value for e in node.value.elts
            if isinstance(e, ast.Constant) and isinstance(e.value, str)
        ]
    return []


def is_private_module(rel: str) -> bool:
    return any(
        part.startswith("_") and not part.startswith("__") for part in rel.split("/")
    )


def import_candidates(rel: str, node: ast.AST) -> list[str]:
    """Dotted module names that an import statement might refer to."""
    out: list[str] = []
    if isinstance(node, ast.Import):
        out += [a.name for a in node.names]
    elif isinstance(node, ast.ImportFrom):
        mod = node.module or ""
        if node.level:
            pkg = rel.split("/")[:-1]
            up = node.level - 1
            if up > len(pkg):
                return out
            base = pkg[: len(pkg) - up]
            base_name = ".".join(base + ([mod] if mod else []))
        else:
            base_name = mod
        if base_name:
            out.append(base_name)
        for a in node.names:
            if a.name != "*":
                out.append((base_name + "." if base_name else "") + a.name)
    return out


COMPOUND = tuple(
    getattr(ast, n) for n in ("If", "Try", "TryStar", "With", "For", "While") if hasattr(ast, n)
)


def collect_functions(body, conditional: bool, direct: list, cond: list) -> None:
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            (cond if conditional else direct).append(node.name)
        elif isinstance(node, COMPOUND):
            for attr in ("body", "orelse", "finalbody"):
                collect_functions(getattr(node, attr, []), True, direct, cond)
            for handler in getattr(node, "handlers", []):
                collect_functions(handler.body, True, direct, cond)


def collect_from_imports(body, rel: str, out: list) -> None:
    """Module-level `from x import y` (also inside module-level if/try), never inside functions."""
    for node in body:
        if isinstance(node, ast.ImportFrom):
            base = from_import_base(rel, node)
            names = [(a.name, a.asname or a.name) for a in node.names if a.name != "*"]
            if base and names:
                out.append((base, names))
        elif isinstance(node, COMPOUND):
            for attr in ("body", "orelse", "finalbody"):
                collect_from_imports(getattr(node, attr, []), rel, out)
            for handler in getattr(node, "handlers", []):
                collect_from_imports(handler.body, rel, out)


def analyze_python(rel: str, text: str) -> dict:
    info = {
        "classes": [], "class_count": 0, "function_count": 0,
        "conditional_function_count": 0, "function_names_sample": [],
        "function_names_truncated": False, "has_docstring": False,
        "main_guard": False, "parse_error": None, "_imports": [],
        "_from_imports": [], "all_exports": [], "declared_symbols": [],
    }
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        info["parse_error"] = str(exc)[:120]
        return info
    info["has_docstring"] = ast.get_docstring(tree) is not None
    classes = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                n for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            classes.append({"name": node.name, "methods": len(methods)})
        elif is_main_guard(node):
            info["main_guard"] = True
        else:
            info["all_exports"].extend(static_all(node))
    direct: list[str] = []
    cond: list[str] = []
    collect_functions(tree.body, False, direct, cond)
    info["class_count"] = len(classes)
    info["function_count"] = len(direct)
    info["conditional_function_count"] = len(cond)
    info["classes"] = classes[:40]
    info["function_names_sample"] = direct[:25]
    info["function_names_truncated"] = len(direct) > 25
    if rel.endswith("__init__.py"):
        collect_from_imports(tree.body, rel, info["_from_imports"])
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            info["_imports"].extend(import_candidates(rel, node))
    info["declared_symbols"] = list(dict.fromkeys(
        n for n in [c["name"] for c in classes] + direct + cond
        if not n.startswith("_")
    ))
    return info


# --------------------------------------------------------------------------- #
# Test mapping and command detection
# --------------------------------------------------------------------------- #
def test_stem(rel: str) -> str:
    stem = Path(rel).name
    stem = re.sub(r"\.(test|spec)\.(js|jsx|ts|tsx)$", "", stem)
    stem = re.sub(r"\.[^.]+$", "", stem)
    stem = re.sub(r"^test_", "", stem)
    stem = re.sub(r"_tests?$", "", stem)
    stem = re.sub(r"Tests?$", "", stem)
    return stem.lower()


def read_package_test_script(root: Path) -> str | None:
    pkg = root / "package.json"
    if not pkg.is_file():
        return None
    try:
        data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
        return (data.get("scripts") or {}).get("test")
    except (OSError, ValueError):
        return None


def suggest_test_command(root: Path, root_manifests: list[str], frameworks: list[str]):
    names = {Path(m).name for m in root_manifests}
    linux = None
    if "pytest" in frameworks:
        linux = "python -m pytest -q"
    elif "unittest" in frameworks:
        linux = "python -m unittest discover -v"
    elif "package.json" in names and read_package_test_script(root):
        linux = "npm test"
    elif "go.mod" in names:
        linux = "go test ./..."
    elif "Cargo.toml" in names:
        linux = "cargo test"
    elif "pom.xml" in names:
        linux = "mvn test"
    windows = linux
    if linux and linux.startswith("python "):
        windows = "py " + linux[len("python "):]
    return linux, windows


def clean_readme(text: str) -> dict:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    title, rest = "", []
    for i, ln in enumerate(lines):
        if ln.startswith("#"):
            title, rest = ln.lstrip("# ").strip(), lines[i + 1:]
            break
    else:
        title, rest = (lines[0], lines[1:]) if lines else ("", [])
    excerpt = " ".join(ln.lstrip("# ").strip() for ln in rest[:6])[:400]
    return {"title": title, "excerpt": excerpt}


def norm_stem(rel: str) -> str:
    """'_termui_impl.py' and 'termui.py' both become 'termui' (same feature area)."""
    stem = Path(rel).stem.lstrip("_")
    for suf in ("_impl", "_internal", "_helpers"):
        if stem.endswith(suf) and len(stem) > len(suf):
            stem = stem[: -len(suf)]
    return stem


def build_symbol_index(records: dict) -> dict:
    """public name -> the ONE module that defines it (ambiguous names dropped)."""
    owners: dict[str, set] = defaultdict(set)
    for rel, rec in records.items():
        if rec["is_test"] or rec["language"] != "Python":
            continue
        for name in rec["declared_symbols"]:
            if len(name) >= 4:
                owners[name].add(rel)
    return {n: next(iter(o)) for n, o in owners.items() if len(o) == 1}


def git_commit(root: Path) -> str | None:
    try:
        res = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        return res.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


# --------------------------------------------------------------------------- #
# Candidate scoring and diverse shortlist
# --------------------------------------------------------------------------- #
def score_candidate(rec: dict) -> tuple[int, list[str]]:
    score, reasons = 0, []
    if rec["related_test_files"]:
        score += 3
        reasons.append(
            f"{len(rec['related_test_files'])} related test file(s) found by "
            "name/import/symbol heuristics (not measured coverage)"
        )
    else:
        reasons.append("no related test files found by heuristics")
    loc = rec["loc"]
    if 50 <= loc <= 400:
        score += 2
        reasons.append(f"good size ({loc} LOC)")
    else:
        score += 1
        reasons.append(f"size {loc} LOC")
    fan_in = rec["fan_in"]
    if 1 <= fan_in <= 5:
        score += 2
        reasons.append(f"used by {fan_in} other module(s)")
    elif fan_in == 0:
        score += 1
        reasons.append("leaf module (low risk to extend)")
    else:
        score += 1
        reasons.append(f"central module used by {fan_in} (high impact; needs careful regression tests)")
    if Path(rec["path"]).name.startswith("_"):
        score -= 2
        reasons.append("private helper module (unlikely public feature target)")
    if rec["definitions"] >= 3:
        score += 1
        reasons.append(f"{rec['definitions']} definitions to build on")
    return score, reasons


def diverse_shortlist(cands: list[dict], n: int) -> list[dict]:
    """Round-robin over codebase areas so picks touch different parts."""
    by_group: dict[str, list[dict]] = defaultdict(list)
    for c in cands:
        by_group[c["area"]].append(c)
    groups = sorted(by_group, key=lambda g: (-by_group[g][0]["score"], g))
    picked: list[dict] = []
    while len(picked) < n and any(by_group.values()):
        for g in groups:
            if by_group[g] and len(picked) < n:
                picked.append(by_group[g].pop(0))
    return picked


# --------------------------------------------------------------------------- #
# Main analysis
# --------------------------------------------------------------------------- #
def analyze(root: Path, min_loc: int, max_loc: int, top_n: int,
            exclude: set[Path] | None = None) -> dict:
    exclude = exclude or set()
    pytest_cfg = read_pytest_config(root)
    py_patterns = PY_TEST_DEFAULTS
    if pytest_cfg and pytest_cfg.get("python_files"):
        pf = pytest_cfg["python_files"]
        py_patterns = pf.split() if isinstance(pf, str) else list(pf)

    records: dict[str, dict] = {}
    py_imports: dict[str, list[str]] = {}
    from_imports: dict[str, list] = {}
    lang_files: Counter = Counter()
    lang_loc: Counter = Counter()
    root_manifests: list[str] = []
    nested_manifests: list[str] = []
    root_manifest_text = ""
    readme = None
    fingerprint_lines: list[str] = []
    saw_unittest = saw_pytest_import = False
    test_idents: dict[str, set] = {}

    for p in iter_files(root, exclude):
        rel = p.relative_to(root).as_posix()
        try:
            data = p.read_bytes()
        except OSError:
            continue
        # normalise line endings so Windows (CRLF) and Linux clones fingerprint the same
        norm = data.replace(b"\r\n", b"\n")
        fingerprint_lines.append(f"{rel}\0{hashlib.sha256(norm).hexdigest()}")
        name, ext = p.name, p.suffix.lower()

        if name in MANIFEST_NAMES or (
            name.startswith("requirements") and ext in (".txt", ".in")
        ):
            if "/" not in rel:
                root_manifests.append(rel)
                root_manifest_text += "\n" + data.decode("utf-8", "ignore").lower()
            else:
                nested_manifests.append(rel)
        if readme is None and name.lower().startswith("readme"):
            readme = (rel, data.decode("utf-8", "ignore"))

        lang = LANG_BY_EXT.get(ext)
        if not lang:
            continue
        text = data.decode("utf-8", "ignore")
        loc = count_loc(text)
        lang_files[lang] += 1
        lang_loc[lang] += loc
        kind = classify_file(rel, lang, py_patterns)
        rec = {
            "path": rel, "language": lang, "loc": loc, "kind": kind,
            "is_test": kind == "test", "is_test_support": kind == "test_support",
            "group": group_of(rel),
            "definitions": len(DEF_RE.findall(text)),
            "classes": [], "class_count": 0, "function_count": 0,
            "conditional_function_count": 0, "function_names_sample": [],
            "function_names_truncated": False, "has_docstring": False,
            "main_guard": False, "parse_error": None, "declared_symbols": [],
            "exported_symbols": [], "is_private_module": is_private_module(rel),
            "fan_in": 0, "fan_out": 0,
            "related_test_files": [], "related_test_evidence": {},
        }
        if lang == "Python":
            info = analyze_python(rel, text)
            py_imports[rel] = info.pop("_imports")
            from_imports[rel] = info.pop("_from_imports")
            rec.update(info)
            rec["declared_symbols"] = rec["declared_symbols"][:40]
            rec["definitions"] = (
                info["class_count"] + info["function_count"]
                + info["conditional_function_count"]
            )
            if kind == "test":
                test_idents[rel] = set(IDENT_RE.findall(text))
                saw_unittest |= "import unittest" in text or "from unittest" in text
                saw_pytest_import |= "import pytest" in text or "from pytest" in text
        records[rel] = rec

    # ---- internal import graph (Python) ----
    dotted: dict[str, str] = {}
    for rel in py_imports:
        parts = rel[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        dotted.setdefault(".".join(parts), rel)
        if parts[0] in ("src", "lib") and len(parts) > 1:
            dotted.setdefault(".".join(parts[1:]), rel)

    # ---- exported API: re-exported by a package __init__, or listed in __all__ ----
    exported: dict[str, set] = defaultdict(set)
    for rel, rec in records.items():
        exported[rel].update(rec["all_exports"])
    for init_rel, items in from_imports.items():
        if records[init_rel]["kind"] != "source":   # tests/__init__.py is not package API
            continue
        for base, names in items:
            target = dotted.get(base)
            if target and target != init_rel:
                exported[target].update(n for n, _ in names if not n.startswith("_"))
    for rel, rec in records.items():
        if rec["language"] != "Python" or rec["kind"] != "source":
            continue
        if rel.endswith("__init__.py"):
            names = {a for _, items in [(0, from_imports.get(rel, []))] for _, ns in items
                     for _, a in ns if not a.startswith("_")} | set(rec["all_exports"])
            rec["exported_symbols"] = sorted(names)[:40]
        else:
            rec["exported_symbols"] = [
                n for n in rec["declared_symbols"] if n in exported[rel]
            ][:40]

    covered_by: dict[str, set] = defaultdict(set)
    edges: set[tuple[str, str]] = set()
    for rel, cands in py_imports.items():
        for cand in cands:
            target = dotted.get(cand)
            if target and target != rel:
                edges.add((rel, target))
    for src, target in sorted(edges):
        if records[src]["is_test"]:
            covered_by[target].add(src)
        elif records[src]["is_test_support"] or records[target]["is_test"] \
                or records[target]["is_test_support"]:
            continue
        else:
            records[target]["fan_in"] += 1
            records[src]["fan_out"] += 1

    # ---- related test files: file name + imports + public symbols used by the test ----
    stem_map: dict[str, list[str]] = defaultdict(list)
    for rel, rec in records.items():
        if rec["is_test"]:
            stem_map[test_stem(rel)].append(rel)
    symbol_index = build_symbol_index(records)
    sym_strength: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for trel, idents in test_idents.items():
        hits: dict[str, list[str]] = defaultdict(list)
        for ident in idents:
            owner = symbol_index.get(ident)
            if owner:
                hits[owner].append(ident)
        for owner, names in hits.items():
            if len(names) >= 2 or any(n[0].isupper() for n in names):
                sym_strength[owner][trel] += len(names)
    for rel, rec in records.items():
        if rec["is_test"] or rec["is_test_support"]:
            continue
        weight: dict[str, int] = defaultdict(int)
        kinds: dict[str, set] = defaultdict(set)
        if Path(rel).name != "__init__.py":  # re-export module: 'import pkg' is not specific
            for t in covered_by.get(rel, set()):
                weight[t] += 1
                kinds[t].add("import")
            for t in stem_map.get(Path(rel).stem.lstrip("_").lower(), []):
                weight[t] += 99
                kinds[t].add("name")
            for t, n in sym_strength.get(rel, {}).items():
                weight[t] += n
                kinds[t].add(f"symbols:{n}")
        ranked = sorted(weight, key=lambda t: (-weight[t], t))[:8]
        rec["related_test_files"] = ranked
        rec["related_test_evidence"] = {t: sorted(kinds[t]) for t in ranked}

    sources = [r for r in records.values() if r["kind"] == "source"]
    tests = [r for r in records.values() if r["kind"] == "test"]
    support = [r for r in records.values() if r["kind"] == "test_support"]
    library = [
        r for r in sources
        if not (set(r["path"].split("/")[:-1]) & CANDIDATE_EXCLUDE_PARTS)
    ]

    # ---- frameworks / libraries / test command (ROOT manifests only) ----
    frameworks = []
    if (
        "pytest" in root_manifest_text or saw_pytest_import
        or "pytest.ini" in root_manifests
    ):
        frameworks.append("pytest")
    if saw_unittest and "pytest" not in frameworks:
        frameworks.append("unittest")
    if "jest" in root_manifest_text:
        frameworks.append("jest")
    own_name = root.resolve().name.lower()  # a project is not its own dependency
    libs = sorted({
        lib for lib in KNOWN_LIBS
        if lib != own_name and re.search(rf"\b{re.escape(lib)}\b", root_manifest_text)
    })
    cmd_linux, cmd_windows = suggest_test_command(root, root_manifests, frameworks)

    entries = sorted(
        r["path"] for r in sources
        if Path(r["path"]).name in ENTRY_NAMES or r["main_guard"]
    )

    # ---- candidate implementation areas ----
    cands = []
    for rec in sources:
        parts = set(rec["path"].split("/")[:-1])
        if (
            rec["parse_error"]
            or Path(rec["path"]).name in CANDIDATE_EXCLUDE_NAMES
            or parts & CANDIDATE_EXCLUDE_PARTS
            or not (min_loc <= rec["loc"] <= max_loc)
        ):
            continue
        score, reasons = score_candidate(rec)
        cands.append({
            "path": rec["path"], "group": rec["group"], "language": rec["language"],
            "loc": rec["loc"], "score": score, "fan_in": rec["fan_in"],
            "related_test_files": rec["related_test_files"],
            "related_test_evidence": rec["related_test_evidence"],
            "reasons": reasons, "is_private_module": rec["is_private_module"],
            "declared_symbols": rec["declared_symbols"][:12],
            "exported_symbols": rec["exported_symbols"][:12],
        })
    few_dirs = len({c["group"] for c in cands}) < max(3, top_n // 2)
    for c in cands:
        c["area"] = f"{c['group']}/{norm_stem(c['path'])}" if few_dirs else c["group"]
    cands.sort(key=lambda c: (-c["score"], c["path"]))
    shortlist = diverse_shortlist([dict(c) for c in cands], top_n)

    primary = lang_loc.most_common(1)[0][0] if lang_loc else None
    fingerprint = hashlib.sha256("\n".join(sorted(fingerprint_lines)).encode()).hexdigest()
    readme_info = None
    if readme:
        readme_info = {"path": readme[0], **clean_readme(readme[1])}

    no_tests = sorted(
        r["path"] for r in library if not r["related_test_files"] and r["loc"] >= min_loc
    )
    return {
        "analyzer_version": ANALYZER_VERSION,
        "scope_note": (
            "candidate_areas are heuristic suggestions of WHERE work could happen, "
            "not feature proposals. Choosing different areas only diversifies code-area "
            "exploration; behavioural distinctness of tasks must be verified separately "
            "at the feature level. related_test_files are heuristic links "
            "(name/import/symbol), not measured coverage. declared_symbols are "
            "non-underscore definitions (including those in private modules); "
            "exported_symbols are the declared symbols that a package __init__ "
            "re-exports or the module lists in __all__."
        ),
        "repo": {
            "name": root.resolve().name,
            "git_commit": git_commit(root),
            "fingerprint_sha256": fingerprint,
        },
        "overview": {
            "source_files": len(sources),
            "library_source_files": len(library),
            "test_files": len(tests),
            "test_support_files": len(support),
            "total_loc": sum(lang_loc.values()), "primary_language": primary,
            "python_library_totals": {
                "classes": sum(r["class_count"] for r in library),
                "top_level_functions": sum(r["function_count"] for r in library),
                "conditional_functions": sum(r["conditional_function_count"] for r in library),
            },
            "languages": {
                k: {"files_incl_tests": lang_files[k], "loc": lang_loc[k]}
                for k in sorted(lang_files)
            },
        },
        "readme": readme_info,
        "manifests": {"root": sorted(root_manifests), "nested": sorted(nested_manifests)},
        "libraries_detected_from_root_manifests": libs,
        "tests": {
            "definition": (
                "test file = Python file matching pytest python_files "
                f"{py_patterns}; test support file = other .py under a tests/ folder"
            ),
            "pytest_config": pytest_cfg,
            "frameworks_guess": frameworks,
            "test_command_linux": cmd_linux,
            "test_command_windows": cmd_windows,
            "test_file_count": len(tests),
            "test_support_file_count": len(support),
            "test_files": sorted(r["path"] for r in tests)[:300],
            "test_support_files": sorted(r["path"] for r in support)[:300],
            "library_sources_without_related_tests_count": len(no_tests),
            "library_sources_without_related_tests": no_tests[:100],
        },
        "entry_points": entries,
        "most_depended_on": [
            {"path": r["path"], "fan_in": r["fan_in"]}
            for r in sorted(sources, key=lambda r: (-r["fan_in"], r["path"]))[:10]
            if r["fan_in"] > 0
        ],
        "modules": sorted(sources, key=lambda r: r["path"]),
        "candidate_areas": cands[:40],
        "diverse_area_shortlist": shortlist,
    }


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #
def markdown_report(s: dict) -> str:
    o, t = s["overview"], s["tests"]
    tot = o["python_library_totals"]
    L = [f"# Repo analysis: {s['repo']['name']}", ""]
    L += [
        f"> {s['scope_note']}", "",
        f"- Analyzer version: {s['analyzer_version']}",
        f"- Git commit: {s['repo']['git_commit'] or 'n/a'}",
        f"- Fingerprint: `{s['repo']['fingerprint_sha256']}`",
        f"- Primary language: {o['primary_language']}",
        f"- Source files: {o['source_files']} (library: {o['library_source_files']}) "
        f"| Test files: {o['test_files']} | Test support files: {o['test_support_files']} "
        f"| Total LOC: {o['total_loc']}",
        f"- Python library totals: {tot['classes']} classes, "
        f"{tot['top_level_functions']} top-level functions, "
        f"{tot['conditional_functions']} conditional (module-level if/try) functions",
        f"- Root manifests: {', '.join(s['manifests']['root']) or 'none'} "
        f"(nested manifests ignored: {len(s['manifests']['nested'])})",
        f"- Libraries (root manifests only): "
        f"{', '.join(s['libraries_detected_from_root_manifests']) or 'none'}",
        f"- Test frameworks: {', '.join(t['frameworks_guess']) or 'unknown'}",
        f"- Suggested test command (Linux/Docker): `{t['test_command_linux']}`",
        f"- Suggested test command (Windows): `{t['test_command_windows']}`", "",
        "## Definitions", f"- {t['definition']}", "",
    ]
    if s["readme"]:
        L += ["## README", f"**{s['readme']['title']}**", "", s["readme"]["excerpt"], ""]
    L += ["## Languages", "| Language | Files (incl. tests) | LOC |", "|---|---|---|"]
    for lang, v in o["languages"].items():
        L.append(f"| {lang} | {v['files_incl_tests']} | {v['loc']} |")
    L += ["", "## Entry points"] + [f"- `{e}`" for e in s["entry_points"]]
    if not s["entry_points"]:
        L.append("- none detected")
    L += ["", "## Most depended-on modules"]
    L += [f"- `{m['path']}` (imported by {m['fan_in']})" for m in s["most_depended_on"]]
    if not s["most_depended_on"]:
        L.append("- none detected")
    L += ["", "## Candidate implementation areas (spread across file areas; not a guarantee of distinct tasks)",
          "| # | File | Area | LOC | Score | Related test files (heuristic, best first) |",
          "|---|---|---|---|---|---|"]
    for i, c in enumerate(s["diverse_area_shortlist"], 1):
        tests = ", ".join(c["related_test_files"][:4]) or "none"
        L.append(f"| {i} | `{c['path']}` | {c['area']} | {c['loc']} | {c['score']} | {tests} |")
    L += ["", "## Why these areas ranked this way"]
    for c in s["diverse_area_shortlist"]:
        L.append(f"- `{c['path']}`: " + "; ".join(c["reasons"]))
        if c["exported_symbols"]:
            L.append("  - exported API: " + ", ".join(c["exported_symbols"]))
        else:
            L.append("  - exported API: none (not re-exported by a package __init__ "
                     "or listed in __all__)")
        if c["declared_symbols"]:
            L.append("  - declared non-underscore symbols"
                     + (" (private module: not public API unless exported above)"
                        if c["is_private_module"] else "")
                     + ": " + ", ".join(c["declared_symbols"]))
    L += ["", f"## Library files with no related test files found "
              f"({t['library_sources_without_related_tests_count']})"]
    L += [f"- `{p}`" for p in t["library_sources_without_related_tests"]] or ["- none"]
    return "\n".join(L) + "\n"


def run_analysis(root: Path, out: Path, top_n: int = 8, min_loc: int = 30,
                 max_loc: int = 5000) -> dict:
    """Analyze `root`, write JSON + Markdown into `out`, return the summary.

    If `out` lives inside the repository, it is excluded from the scan and the
    fingerprint, so generated reports can never change the repo fingerprint.
    """
    root_resolved, out_resolved = root.resolve(), out.resolve()
    if out_resolved == root_resolved:
        raise ValueError("output folder must not be the repository root")
    exclude: set[Path] = set()
    if root_resolved in out_resolved.parents:
        exclude.add(out_resolved)
    summary = analyze(root, min_loc, max_loc, top_n, exclude)
    out.mkdir(parents=True, exist_ok=True)
    # newline="\n" keeps the bytes identical on Windows and Linux (no CRLF translation)
    for name, content in (
        ("repo_analysis.json", json.dumps(summary, indent=2, sort_keys=True)),
        ("repo_analysis.md", markdown_report(summary)),
    ):
        with open(out / name, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="SpecMill repo analyzer (pipeline stage 1)")
    ap.add_argument("repo", help="path to the repository to analyze")
    ap.add_argument("--out", default="logs", help="output folder (default: logs)")
    ap.add_argument("--top", type=int, default=8, help="shortlist size (default: 8)")
    ap.add_argument("--min-loc", type=int, default=30)
    ap.add_argument("--max-loc", type=int, default=5000)
    args = ap.parse_args()

    root = Path(args.repo)
    if not root.is_dir():
        print(f"ERROR: '{args.repo}' is not a folder", file=sys.stderr)
        return 1
    try:
        summary = run_analysis(root, Path(args.out), args.top, args.min_loc, args.max_loc)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    o = summary["overview"]
    print(f"Repo: {summary['repo']['name']}  ({o['primary_language']})")
    print(f"Source files: {o['source_files']}  Test files: {o['test_files']}  "
          f"Test support files: {o['test_support_files']}  LOC: {o['total_loc']}")
    print(f"Test command: {summary['tests']['test_command_windows']}")
    print("Candidate implementation areas (diverse):")
    for i, c in enumerate(summary["diverse_area_shortlist"], 1):
        print(f"  {i}. {c['path']}  [area={c['area']}, score={c['score']}]")
    print(f"Saved: {Path(args.out) / 'repo_analysis.json'} and "
          f"{Path(args.out) / 'repo_analysis.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
