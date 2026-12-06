import subprocess

from pathlib import Path

from specmill.task_generation import GeneratedImplementation
from specmill.task_validation import validate_generated_implementation


def git(root, *args):
    subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )


def test_nop_and_oracle_validation(tmp_path):
    repo = tmp_path / "demo"
    repo.mkdir()

    (repo / "src" / "demo").mkdir(parents=True)
    (repo / "tests").mkdir()

    (repo / "src" / "demo" / "__init__.py").write_text(
        "",
        encoding="utf-8",
    )

    (repo / "src" / "demo" / "core.py").write_text(
        'class Feature:\n'
        '    def __init__(self):\n'
        '        self.name = "demo"\n',
        encoding="utf-8",
    )

    (repo / "tests" / "test_existing.py").write_text(
        "from demo.core import Feature\n\n"
        "def test_default_name():\n"
        '    assert Feature().name == "demo"\n',
        encoding="utf-8",
    )

    (repo / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n',
        encoding="utf-8",
    )

    git(repo, "init")
    git(repo, "config", "user.email", "specmill@example.invalid")
    git(repo, "config", "user.name", "SpecMill Tests")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Create test repository")

    base_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        text=True,
    ).strip()

    patch = (
        "diff --git a/src/demo/core.py b/src/demo/core.py\n"
        "--- a/src/demo/core.py\n"
        "+++ b/src/demo/core.py\n"
        "@@ -1,3 +1,3 @@\n"
        " class Feature:\n"
        "-    def __init__(self):\n"
        "+    def __init__(self, name='demo'):\n"
        "-        self.name = \"demo\"\n"
        "+        self.name = name\n"
    )

    implementation = GeneratedImplementation(
        reference_patch=patch,
        feature_tests={
            "test_feature.py": (
                "from demo.core import Feature\n\n"
                "def test_custom_name():\n"
                '    assert Feature(name="custom").name == "custom"\n'
            ),
        },
        feature_node_ids=(
            "test_feature.py::test_custom_name",
        ),
        implementation_summary="Add an optional custom name.",
    )

    result = validate_generated_implementation(
        repository_path=repo,
        base_commit=base_commit,
        candidate_id="AUTO-001",
        allowed_paths=["src/demo/core.py"],
        implementation=implementation,
        regression_node_ids=[
            "tests/test_existing.py::test_default_name",
        ],
        output_dir=tmp_path / "evidence",
    )

    assert result.nop_feature.total == 1
    assert result.nop_feature.passed == 0
    assert result.nop_feature.failed == 1

    assert result.oracle_feature.total == 1
    assert result.oracle_feature.passed == 1
    assert result.oracle_regression.passed == 1

    assert result.changed_source_files == ("src/demo/core.py",)

    assert (repo / "src/demo/core.py").read_text(encoding="utf-8") == (
        'class Feature:\n'
        '    def __init__(self):\n'
        '        self.name = "demo"\n'
    )