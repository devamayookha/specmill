from dataclasses import replace

import pytest

from specmill.task_artifacts import TaskArtifactError, TaskArtifacts


@pytest.fixture
def valid_artifacts():
    return TaskArtifacts(
        task_id="click-choice-aliases",
        title="Add Choice aliases",
        instruction="Add optional aliases to Choice.",
        repository_url="https://github.com/pallets/click",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        reference_patch="diff --git a/example.py b/example.py\n",
        feature_tests={
            "test_types/test_aliases.py": "def test_alias():\n    assert True\n",
        },
        regression_tests={
            "test_types/test_choice.py": "def test_choice():\n    assert True\n",
        },
        fail_to_pass=["test_types/test_aliases.py::test_alias"],
        pass_to_pass=["test_types/test_choice.py::test_choice"],
        support_files={"conftest.py": "import pytest\n"},
        keywords=["python", "click"],
    )


def test_valid_artifacts_pass(valid_artifacts):
    valid_artifacts.validate()


@pytest.mark.parametrize("task_id", ["", "../escape", "Uppercase", "two words"])
def test_invalid_task_id_rejected(valid_artifacts, task_id):
    with pytest.raises(TaskArtifactError):
        replace(valid_artifacts, task_id=task_id).validate()


def test_short_commit_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="40-character"):
        replace(valid_artifacts, base_commit="abc123").validate()


def test_non_https_repository_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="HTTPS"):
        replace(
            valid_artifacts,
            repository_url="http://github.com/pallets/click",
        ).validate()


def test_empty_patch_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="reference_patch"):
        replace(valid_artifacts, reference_patch="").validate()


def test_missing_feature_tests_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="feature_tests"):
        replace(valid_artifacts, feature_tests={}).validate()


@pytest.mark.parametrize(
    "path",
    [
        "../escape.py",
        "/absolute.py",
        r"nested\windows.py",
        "nested/__pycache__/test.py",
        "nested/test.pyc",
        "./test.py",
    ],
)
def test_unsafe_test_paths_rejected(valid_artifacts, path):
    with pytest.raises(TaskArtifactError):
        replace(
            valid_artifacts,
            feature_tests={path: "def test_x(): pass"},
            fail_to_pass=[f"{path}::test_x"],
        ).validate()


def test_feature_manifest_must_reference_feature_test(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="not supplied"):
        replace(
            valid_artifacts,
            fail_to_pass=["test_types/missing.py::test_missing"],
        ).validate()


def test_regression_manifest_must_reference_regression_test(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="not supplied"):
        replace(
            valid_artifacts,
            pass_to_pass=["test_types/missing.py::test_missing"],
        ).validate()


def test_manifests_must_not_overlap(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="must not overlap"):
        replace(
            valid_artifacts,
            pass_to_pass=valid_artifacts.fail_to_pass,
        ).validate()


def test_test_file_cannot_be_both_categories(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="both a feature"):
        replace(
            valid_artifacts,
            regression_tests=valid_artifacts.feature_tests,
        ).validate()


def test_support_file_cannot_overwrite_test_file(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="cannot overwrite"):
        replace(
            valid_artifacts,
            support_files={
                "test_types/test_aliases.py": "malicious overwrite"
            },
        ).validate()


def test_duplicate_node_ids_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="duplicate"):
        replace(
            valid_artifacts,
            fail_to_pass=[
                "test_types/test_aliases.py::test_alias",
                "test_types/test_aliases.py::test_alias",
            ],
        ).validate()


def test_non_string_manifest_item_rejected(valid_artifacts):
    with pytest.raises(TaskArtifactError, match="non-empty string"):
        replace(
            valid_artifacts,
            fail_to_pass=[{"unexpected": "object"}],
        ).validate()
