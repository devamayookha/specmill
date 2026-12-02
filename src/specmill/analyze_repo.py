#!/usr/bin/env python3
"""
analyze_repo.py - Stage 1 of the Kalibre "Coding Task Factory" pipeline.

What it does
    Scans ANY software repository (Python gets deep analysis, other languages
    get lightweight analysis) and writes an evidence-friendly report that later
    pipeline stages use to propose feature-development tasks:

      * languages, size, manifests, libraries, README summary
      * test files, test framework guess, suggested test command
      * entry points and the internal import graph (fan-in / fan-out)
      * which source modules have related tests (regression safety), found by
        file name, imports AND by which public symbols a test file uses
      * a scored list of "feature candidates" + a DIVERSE shortlist
        (one pick per area of the codebase first, so the 5 tasks differ)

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
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ANALYZER_VERSION = "0.2.0"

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

TEST_PATTERNS = [re.compile(p) for p in (
    r"(^|/)test_[^/]*\.py$", r"[^/]*_test\.py$", r"[^/]*_test\.go$",
    r"[^/]*\.(test|spec)\.(js|jsx|ts|tsx)$", r"(^|/)tests?/", r"(^|/)__tests__/",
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
def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")
        )
        for name in sorted(filenames):
            p = Path(dirpath) / name
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield p


def is_test_file(rel: str) -> bool:
    return any(p.search(rel) for p in TEST_PATTERNS)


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


def analyze_python(rel: str, text: str) -> dict:
    info = {
        "classes": [], "functions": [], "has_docstring": False,
        "main_guard": False, "parse_error": None, "_imports": [],
        "public_symbols": [],
    }
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        info["parse_error"] = str(exc)[:120]
        return info
    info["has_docstring"] = ast.get_docstring(tree) is not None
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                n for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            info["classes"].append({"name": node.name, "methods": len(methods)})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"].append(node.name)
        elif is_main_guard(node):
            info["main_guard"] = True
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            info["_imports"].extend(import_candidates(rel, node))
    info["public_symbols"] = list(dict.fromkeys(
        n for n in [c["name"] for c in info["classes"]] + info["functions"]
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


def suggest_test_command(root: Path, manifests: list[str], frameworks: list[str]):
    names = {Path(m).name for m in manifests}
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
        for name in rec["public_symbols"]:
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
    if rec["tests"]:
        score += 3
        reasons.append(f"{len(rec['tests'])} related test file(s) (regression safety)")
        if len(rec["tests"]) >= 3:
            score += 1
            reasons.append("well covered by tests")
    else:
        reasons.append("no related tests found")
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
def analyze(root: Path, min_loc: int, max_loc: int, top_n: int) -> dict:
    records: dict[str, dict] = {}
    py_imports: dict[str, list[str]] = {}
    lang_files: Counter = Counter()
    lang_loc: Counter = Counter()
    manifests: list[str] = []
    manifest_text = ""
    readme = None
    fingerprint_lines: list[str] = []
    saw_unittest = saw_pytest_import = False
    test_idents: dict[str, set] = {}

    for p in iter_files(root):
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
            manifests.append(rel)
            manifest_text += "\n" + data.decode("utf-8", "ignore").lower()
        if readme is None and name.lower().startswith("readme"):
            readme = (rel, data.decode("utf-8", "ignore"))

        lang = LANG_BY_EXT.get(ext)
        if not lang:
            continue
        text = data.decode("utf-8", "ignore")
        loc = count_loc(text)
        lang_files[lang] += 1
        lang_loc[lang] += loc
        rec = {
            "path": rel, "language": lang, "loc": loc,
            "is_test": is_test_file(rel), "group": group_of(rel),
            "definitions": len(DEF_RE.findall(text)),
            "classes": [], "functions": [], "has_docstring": False,
            "main_guard": False, "parse_error": None,
            "public_symbols": [], "fan_in": 0, "fan_out": 0, "tests": [],
        }
        if lang == "Python":
            info = analyze_python(rel, text)
            py_imports[rel] = info.pop("_imports")
            rec.update(info)
            rec["functions"] = rec["functions"][:25]
            rec["public_symbols"] = rec["public_symbols"][:40]
            rec["definitions"] = len(info["classes"]) + len(info["functions"])
            if rec["is_test"]:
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
        elif not records[target]["is_test"]:
            records[target]["fan_in"] += 1
            records[src]["fan_out"] += 1

    # ---- test mapping: file name + imports + public symbols used by the test ----
    stem_map: dict[str, list[str]] = defaultdict(list)
    for rel, rec in records.items():
        if rec["is_test"]:
            stem_map[test_stem(rel)].append(rel)
    symbol_index = build_symbol_index(records)
    evidence: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for trel, idents in test_idents.items():
        hits: dict[str, list[str]] = defaultdict(list)
        for name in idents:
            owner = symbol_index.get(name)
            if owner:
                hits[owner].append(name)
        for owner, names in hits.items():
            strength = len(names)
            if strength >= 2 or any(n[0].isupper() for n in names):
                evidence[owner][trel] += strength
    for rel, rec in records.items():
        if rec["is_test"]:
            continue
        ev: dict[str, int] = defaultdict(int)
        for t in covered_by.get(rel, set()):
            ev[t] += 1
        for t in stem_map.get(Path(rel).stem.lstrip("_").lower(), []):
            ev[t] += 99
        for t, n in evidence.get(rel, {}).items():
            ev[t] += n
        if Path(rel).name == "__init__.py":
            ev = defaultdict(int)  # re-export module: tests of 'import pkg' are not specific
        ranked = sorted(ev, key=lambda t: (-ev[t], t))[:8]
        rec["tests"] = ranked

    sources = [r for r in records.values() if not r["is_test"]]
    tests = [r for r in records.values() if r["is_test"]]

    # ---- frameworks / libraries / test command ----
    frameworks = []
    if (
        "pytest" in manifest_text or saw_pytest_import
        or any(Path(m).name == "pytest.ini" for m in manifests)
    ):
        frameworks.append("pytest")
    if saw_unittest and "pytest" not in frameworks:
        frameworks.append("unittest")
    if "jest" in manifest_text:
        frameworks.append("jest")
    libs = sorted(
        {lib for lib in KNOWN_LIBS if re.search(rf"\b{re.escape(lib)}\b", manifest_text)}
    )
    cmd_linux, cmd_windows = suggest_test_command(root, manifests, frameworks)

    # ---- entry points ----
    entries = sorted(
        r["path"] for r in sources
        if Path(r["path"]).name in ENTRY_NAMES or r["main_guard"]
    )

    # ---- feature candidates ----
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
            "related_tests": rec["tests"], "reasons": reasons,
            "public_symbols": rec["public_symbols"][:12],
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

    return {
        "analyzer_version": ANALYZER_VERSION,
        "repo": {
            "name": root.resolve().name,
            "git_commit": git_commit(root),
            "fingerprint_sha256": fingerprint,
        },
        "overview": {
            "source_files": len(sources), "test_files": len(tests),
            "total_loc": sum(lang_loc.values()), "primary_language": primary,
            "languages": {
                k: {"files": lang_files[k], "loc": lang_loc[k]}
                for k in sorted(lang_files)
            },
        },
        "readme": readme_info,
        "manifests": sorted(manifests),
        "libraries_detected": libs,
        "tests": {
            "frameworks_guess": frameworks,
            "test_command_linux": cmd_linux,
            "test_command_windows": cmd_windows,
            "test_files": sorted(r["path"] for r in tests)[:100],
            "sources_without_tests": sorted(
                r["path"] for r in sources
                if not r["tests"] and r["loc"] >= min_loc
                and not (set(r["path"].split("/")[:-1]) & CANDIDATE_EXCLUDE_PARTS)
            )[:50],
        },
        "entry_points": entries,
        "most_depended_on": [
            {"path": r["path"], "fan_in": r["fan_in"]}
            for r in sorted(sources, key=lambda r: (-r["fan_in"], r["path"]))[:10]
            if r["fan_in"] > 0
        ],
        "modules": sorted(sources, key=lambda r: r["path"]),
        "feature_candidates": cands[:40],
        "diverse_shortlist": shortlist,
    }


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #
def markdown_report(s: dict) -> str:
    o, t = s["overview"], s["tests"]
    L = [f"# Repo analysis: {s['repo']['name']}", ""]
    L += [
        f"- Analyzer version: {s['analyzer_version']}",
        f"- Git commit: {s['repo']['git_commit'] or 'n/a'}",
        f"- Fingerprint: `{s['repo']['fingerprint_sha256'][:16]}...`",
        f"- Primary language: {o['primary_language']}",
        f"- Source files: {o['source_files']} | Test files: {o['test_files']} "
        f"| Total LOC: {o['total_loc']}",
        f"- Libraries detected: {', '.join(s['libraries_detected']) or 'none'}",
        f"- Test frameworks: {', '.join(t['frameworks_guess']) or 'unknown'}",
        f"- Suggested test command (Linux/Docker): `{t['test_command_linux']}`",
        f"- Suggested test command (Windows): `{t['test_command_windows']}`", "",
    ]
    if s["readme"]:
        L += ["## README", f"**{s['readme']['title']}**", "", s["readme"]["excerpt"], ""]
    L += ["## Languages", "| Language | Files (incl. tests) | LOC |", "|---|---|---|"]
    for lang, v in o["languages"].items():
        L.append(f"| {lang} | {v['files']} | {v['loc']} |")
    L += ["", "## Entry points"] + [f"- `{e}`" for e in s["entry_points"]]
    if not s["entry_points"]:
        L.append("- none detected")
    L += ["", "## Most depended-on modules"]
    L += [f"- `{m['path']}` (used by {m['fan_in']})" for m in s["most_depended_on"]]
    if not s["most_depended_on"]:
        L.append("- none detected")
    L += ["", "## Diverse feature shortlist (one area at a time)",
          "| # | File | Area | LOC | Score | Related tests (best first) |", "|---|---|---|---|---|---|"]
    for i, c in enumerate(s["diverse_shortlist"], 1):
        tests = ", ".join(c["related_tests"][:4]) or "none"
        L.append(f"| {i} | `{c['path']}` | {c['area']} | {c['loc']} | {c['score']} | {tests} |")
    L += ["", "## Why these were picked"]
    for c in s["diverse_shortlist"]:
        L.append(f"- `{c['path']}`: " + "; ".join(c["reasons"]))
        if c["public_symbols"]:
            L.append("  - public symbols: " + ", ".join(c["public_symbols"]))
    L += ["", "## Source files with no related tests (first 50)"]
    L += [f"- `{p}`" for p in t["sources_without_tests"]] or ["- none"]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Kalibre repo analyzer (pipeline stage 1)")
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

    summary = analyze(root, args.min_loc, args.max_loc, args.top)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "repo_analysis.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    (out / "repo_analysis.md").write_text(markdown_report(summary), encoding="utf-8")

    o = summary["overview"]
    print(f"Repo: {summary['repo']['name']}  ({o['primary_language']})")
    print(f"Source files: {o['source_files']}  Test files: {o['test_files']}  LOC: {o['total_loc']}")
    print(f"Test command: {summary['tests']['test_command_windows']}")
    print("Diverse shortlist:")
    for i, c in enumerate(summary["diverse_shortlist"], 1):
        print(f"  {i}. {c['path']}  [area={c['area']}, score={c['score']}]")
    print(f"Saved: {out / 'repo_analysis.json'} and {out / 'repo_analysis.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
