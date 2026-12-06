import json

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 compatibility
    import tomli as tomllib

import pytest

from specmill.task_artifacts import TaskArtifacts
from specmill.task_packager import (
    TaskPackagingError,
    build_harbor_task,
)


@pytest.fixture
def artifacts():
    return TaskArtifacts(
        task_id="click-choice-aliases",
        title="Add Choice aliases",
        instruction="# Add Choice aliases\n\nImplement alias support.",
        repository_url="https://github.com/pallets/click",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        reference_patch=(
            "diff --git a/src/click/example.py b/src/click/example.py\n"
            "index 1234567..abcdef0 100644\n"
            "--- a/src/click/example.py\n"
            "+++ b/src/click/example.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        ),
        feature_tests={
            "test_types/test_aliases.py": (
                "def test_alias_resolves():\n"
                "    assert True\n"
            ),
        },
        regression_tests={
            "test_types/test_choice.py": (
                "def test_existing_choice():\n"
                "    assert True\n"
            ),
        },
        fail_to_pass=[
            "test_types/test_aliases.py::test_alias_resolves"
        ],
        pass_to_pass=[
            "test_types/test_choice.py::test_existing_choice"
        ],
        support_files={
            "conftest.py": "import pytest\n",
        },
        authors=["SpecMill"],
        keywords=["python", "click", "pytest"],
    )


def test_build_creates_required_harbor_structure(tmp_path, artifacts):
    output = tmp_path / "task"

    result = build_harbor_task(artifacts, output)

    assert result == output.resolve()

    required = [
        "instruction.md",
        "README.md",
        "task.toml",
        "environment/Dockerfile",
        "solution/reference.patch",
        "solution/solve.sh",
        "tests/Dockerfile",
        "tests/run_tests.py",
        "tests/test.sh",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
        "tests/test_types/test_aliases.py",
        "tests/test_types/test_choice.py",
        "tests/conftest.py",
    ]

    for relative in required:
        assert (output / relative).is_file(), relative


def test_task_metadata_is_valid_toml(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")

    metadata = tomllib.loads(
        (output / "task.toml").read_text(encoding="utf-8")
    )

    assert metadata["schema_version"] == "1.4"
    assert metadata["task"]["name"] == "specmill/click-choice-aliases"
    assert metadata["metadata"]["repository"] == artifacts.repository_url
    assert metadata["metadata"]["base_commit"] == artifacts.base_commit
    assert metadata["artifacts"] == ["/app/src/click"]


def test_manifests_match_artifact_contract(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")

    feature = json.loads(
        (output / "tests/fail_to_pass.json").read_text(encoding="utf-8")
    )
    regression = json.loads(
        (output / "tests/pass_to_pass.json").read_text(encoding="utf-8")
    )

    assert feature == list(artifacts.fail_to_pass)
    assert regression == list(artifacts.pass_to_pass)


def test_solution_script_checks_patch_before_applying(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")
    script = (output / "solution/solve.sh").read_text(encoding="utf-8")

    assert "git apply --check" in script
    assert "git apply /solution/reference.patch" in script


def test_dockerfiles_use_pinned_repository_commit(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")
    dockerfile = (
        output / "environment/Dockerfile"
    ).read_text(encoding="utf-8")

    assert artifacts.repository_url in dockerfile
    assert artifacts.base_commit in dockerfile
    assert "git rev-parse HEAD" in dockerfile


def test_runner_checks_regression_and_feature_suites(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")
    runner = (
        output / "tests/run_tests.py"
    ).read_text(encoding="utf-8")

    assert 'load_manifest("pass_to_pass.json")' in runner
    assert 'load_manifest("fail_to_pass.json")' in runner
    assert 'regression["skipped"] == 0' in runner
    assert 'feature["exit_code"] in (0, 1)' in runner
    assert 'reward_path.write_text' in runner


def test_existing_output_is_never_overwritten(tmp_path, artifacts):
    output = tmp_path / "existing"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("preserve me", encoding="utf-8")

    with pytest.raises(TaskPackagingError, match="refusing to overwrite"):
        build_harbor_task(artifacts, output)

    assert marker.read_text(encoding="utf-8") == "preserve me"


def test_invalid_artifacts_do_not_create_output(tmp_path, artifacts):
    invalid = TaskArtifacts(
        task_id="../unsafe",
        title=artifacts.title,
        instruction=artifacts.instruction,
        repository_url=artifacts.repository_url,
        base_commit=artifacts.base_commit,
        reference_patch=artifacts.reference_patch,
        feature_tests=artifacts.feature_tests,
        regression_tests=artifacts.regression_tests,
        fail_to_pass=artifacts.fail_to_pass,
        pass_to_pass=artifacts.pass_to_pass if False else artifacts.pass_to_pass,
    )
    output = tmp_path / "invalid-task"

    with pytest.raises(TaskPackagingError, match="Invalid task artifacts"):
        build_harbor_task(invalid, output)

    assert not output.exists()


def test_generated_package_excludes_python_cache_files(tmp_path, artifacts):
    output = build_harbor_task(artifacts, tmp_path / "task")

    assert not list(output.rglob("__pycache__"))
    assert not list(output.rglob("*.pyc"))
    assert not list(output.rglob(".pytest_cache"))