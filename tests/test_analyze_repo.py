"""Automated tests for the repo analyzer (pipeline stage 1).

Run from the repository root:   py -m pytest tests/test_analyze_repo.py -q
Every test builds a tiny synthetic repository in a temp folder, so the tests
need no network, no Docker and no copy of Click.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "specmill"))
import analyze_repo as ar  # noqa: E402


def write(root: Path, rel: str, text: str = "", *, newline: str | None = None) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline=newline) as fh:
        fh.write(text)


def many_functions(n: int, prefix: str = "fn") -> str:
    return "\n".join(f"def {prefix}{i}(x):\n    return x + {i}\n" for i in range(n))


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "demo"
    write(root, "pyproject.toml",
          '[project]\nname = "demo"\ndependencies = ["pytest"]\n'
          '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    write(root, "src/demo/__init__.py", "")
    write(root, "src/demo/core.py",
          "class Widget:\n    pass\n\ndef build_widget():\n    return Widget()\n\n"
          "def tidy_widget(w):\n    return w\n" + many_functions(30, "core_"))
    write(root, "src/demo/utils.py", many_functions(40, "util_"))
    write(root, "tests/test_basic.py",
          "import pytest\nfrom demo.core import Widget, build_widget\n\n"
          "def test_a():\n    assert Widget and build_widget\n")
    write(root, "tests/conftest.py", "import pytest\n")
    write(root, "tests/helpers.py", "def helper():\n    return 1\n")
    write(root, "tests/typing/typing_demo.py", "x = 1\n")
    write(root, "examples/app/pyproject.toml", '[project]\ndependencies = ["flask"]\n')
    return root


def run(root: Path, out: Path, **kw):
    return ar.run_analysis(root, out, min_loc=1, **kw)


def test_output_is_deterministic(repo, tmp_path):
    run(repo, tmp_path / "o1")
    run(repo, tmp_path / "o2")
    for name in ("repo_analysis.json", "repo_analysis.md"):
        assert (tmp_path / "o1" / name).read_bytes() == (tmp_path / "o2" / name).read_bytes()


def test_fingerprint_ignores_line_endings(tmp_path):
    lf, crlf = tmp_path / "lf" / "r", tmp_path / "crlf" / "r"
    for root, nl in ((lf, "\n"), (crlf, "\r\n")):
        write(root, "a.py", "x = 1\ny = 2\n", newline=nl)
    assert (run(lf, tmp_path / "o1")["repo"]["fingerprint_sha256"]
            == run(crlf, tmp_path / "o2")["repo"]["fingerprint_sha256"])


def test_generated_output_inside_repo_is_excluded_from_fingerprint(repo):
    first = run(repo, repo / "logs")["repo"]["fingerprint_sha256"]
    second = run(repo, repo / "logs")["repo"]["fingerprint_sha256"]  # logs/ now exists
    assert first == second


def test_output_folder_must_not_be_repo_root(repo):
    with pytest.raises(ValueError):
        ar.run_analysis(repo, repo)


def test_fingerprint_changes_when_a_source_file_changes(repo, tmp_path):
    before = run(repo, tmp_path / "o1")["repo"]["fingerprint_sha256"]
    write(repo, "src/demo/utils.py", many_functions(41, "util_"))
    after = run(repo, tmp_path / "o2")["repo"]["fingerprint_sha256"]
    assert before != after


def test_test_file_definition(repo, tmp_path):
    s = run(repo, tmp_path / "o")
    assert s["overview"]["test_files"] == 1                      # tests/test_basic.py
    assert s["overview"]["test_support_files"] == 3              # conftest, helpers, typing_demo
    assert s["tests"]["test_files"] == ["tests/test_basic.py"]
    assert "tests/conftest.py" in s["tests"]["test_support_files"]
    assert s["tests"]["pytest_config"]["testpaths"] == ["tests"]


def test_custom_python_files_setting_is_respected(tmp_path):
    root = tmp_path / "r"
    write(root, "pyproject.toml",
          '[tool.pytest.ini_options]\npython_files = ["check_*.py"]\n')
    write(root, "tests/check_one.py", "def test_x():\n    pass\n")
    write(root, "tests/test_ignored.py", "def test_y():\n    pass\n")
    s = run(root, tmp_path / "o")
    assert s["tests"]["test_files"] == ["tests/check_one.py"]


def test_function_counts_are_not_limited_by_display_truncation(repo, tmp_path):
    s = run(repo, tmp_path / "o")
    utils = next(m for m in s["modules"] if m["path"] == "src/demo/utils.py")
    assert utils["function_count"] == 40
    assert len(utils["function_names_sample"]) == 25
    assert utils["function_names_truncated"] is True
    totals = s["overview"]["python_library_totals"]
    assert totals["top_level_functions"] == 2 + 30 + 40          # core + core_* + util_*
    assert totals["classes"] == 1


def test_conditional_functions_are_counted_separately(tmp_path):
    root = tmp_path / "r"
    write(root, "pkg/mod.py",
          "import sys\n\ndef plain():\n    pass\n\n"
          "if sys.platform == 'win32':\n    def win_only():\n        pass\n"
          "else:\n    def posix_only():\n        pass\n")
    s = run(root, tmp_path / "o")
    mod = next(m for m in s["modules"] if m["path"] == "pkg/mod.py")
    assert (mod["function_count"], mod["conditional_function_count"]) == (1, 2)


def test_root_and_nested_manifests_are_separated(repo, tmp_path):
    s = run(repo, tmp_path / "o")
    assert s["manifests"]["root"] == ["pyproject.toml"]
    assert s["manifests"]["nested"] == ["examples/app/pyproject.toml"]
    assert "flask" not in s["libraries_detected_from_root_manifests"]   # only in nested example
    assert "pytest" in s["libraries_detected_from_root_manifests"]
    assert s["tests"]["test_command_linux"] == "python -m pytest -q"


def test_related_tests_come_with_evidence_and_no_coverage_claim(repo, tmp_path):
    s = run(repo, tmp_path / "o")
    core = next(m for m in s["modules"] if m["path"] == "src/demo/core.py")
    assert core["related_test_files"] == ["tests/test_basic.py"]
    kinds = core["related_test_evidence"]["tests/test_basic.py"]
    assert any(k.startswith("symbols:") for k in kinds)
    report = (tmp_path / "o" / "repo_analysis.md").read_text(encoding="utf-8")
    assert "well covered" not in report.lower()
    assert "not measured coverage" in report or "not measured coverage" in " ".join(
        r for c in s["candidate_areas"] for r in c["reasons"])


def test_candidates_are_named_areas_not_features(repo, tmp_path):
    s = run(repo, tmp_path / "o")
    assert "candidate_areas" in s and "diverse_area_shortlist" in s
    assert "feature_candidates" not in s and "diverse_shortlist" not in s
    assert "not feature proposals" in s["scope_note"]


def test_support_files_do_not_count_as_importers(repo, tmp_path):
    write(repo, "tests/helpers.py", "from demo.core import Widget\n")
    s = run(repo, tmp_path / "o")
    core = next(m for m in s["modules"] if m["path"] == "src/demo/core.py")
    assert core["fan_in"] == 0


def test_repro_check_writes_evidence(repo, tmp_path):
    import repro_check
    out = tmp_path / "evidence"
    argv = sys.argv
    sys.argv = ["repro_check.py", str(repo), "--out", str(out), "--runs", "3"]
    try:
        assert repro_check.main() == 0
    finally:
        sys.argv = argv
    text = (out / "REPRODUCIBILITY.md").read_text(encoding="utf-8")
    assert "PASS" in text and "Python:" in text and "OS:" in text
    assert (out / "repo_analysis.json").is_file()


def test_outputs_use_unix_newlines_on_every_os(repo, tmp_path):
    run(repo, tmp_path / "o")
    for name in ("repo_analysis.json", "repo_analysis.md"):
        assert b"\r\n" not in (tmp_path / "o" / name).read_bytes()
