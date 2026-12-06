import json

import pytest

from specmill.task_generation import (
    RecordingProvider,
    ReplayProvider,
    TaskGenerationError,
    build_generation_prompt,
    parse_generation_response,
)


@pytest.fixture
def candidate():
    return {
        "id": "CLICK-002",
        "title": "Add allowed file extensions to Path",
        "description": (
            "Allow Path parameters to restrict accepted file suffixes "
            "through an optional allowed_extensions argument."
        ),
        "affected_modules": ["src/click/types.py"],
        "acceptance_criteria": [
            "Existing Path parameters remain backward compatible.",
            "Allowed extensions are accepted.",
            "Disallowed extensions are rejected.",
        ],
        "test_scenarios": [
            "Accept a file with an allowed suffix.",
            "Reject a file with a disallowed suffix.",
            "Preserve existing directory behaviour.",
        ],
    }


@pytest.fixture
def valid_response():
    patch = (
        "diff --git a/src/click/types.py b/src/click/types.py\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
    )

    return {
        "implementation_summary": "Adds optional extension filtering.",
        "reference_patch": patch,
        "feature_tests": {
            "test_types/test_path_extensions.py": (
                "def test_accepts_allowed_extension():\n"
                "    assert True\n\n"
                "def test_rejects_disallowed_extension():\n"
                "    assert True\n\n"
                "def test_preserves_existing_behaviour():\n"
                "    assert True\n"
            )
        },
        "feature_node_ids": [
            "test_types/test_path_extensions.py::test_accepts_allowed_extension",
            "test_types/test_path_extensions.py::test_rejects_disallowed_extension",
            "test_types/test_path_extensions.py::test_preserves_existing_behaviour",
        ],
    }


def test_prompt_contains_candidate_and_source(candidate):
    prompt = build_generation_prompt(
        candidate,
        {"src/click/types.py": "class Path: pass"},
    )

    assert "CLICK-002" in prompt
    assert "allowed_extensions" in prompt
    assert "class Path: pass" in prompt
    assert "Do not generate regression tests" in prompt


def test_prompt_rejects_missing_source(candidate):
    with pytest.raises(TaskGenerationError, match="exactly"):
        build_generation_prompt(candidate, {"src/click/core.py": "class X: pass"})


def test_prompt_rejects_oversized_source(candidate):
    with pytest.raises(TaskGenerationError, match="oversized"):
        build_generation_prompt(
            candidate,
            {"src/click/types.py": "x" * 30001},
        )


def test_valid_response_is_parsed(candidate, valid_response):
    result = parse_generation_response(
        json.dumps(valid_response),
        candidate["affected_modules"],
    )

    assert result.implementation_summary.startswith("Adds optional")
    assert len(result.feature_tests) == 1
    assert len(result.feature_node_ids) == 3


def test_markdown_json_wrapper_is_accepted(candidate, valid_response):
    response = "```json\n" + json.dumps(valid_response) + "\n```"

    result = parse_generation_response(
        response,
        candidate["affected_modules"],
    )

    assert len(result.feature_node_ids) == 3


def test_invalid_json_is_rejected(candidate):
    with pytest.raises(TaskGenerationError, match="valid JSON"):
        parse_generation_response("{not json", candidate["affected_modules"])


def test_patch_outside_allowed_files_is_rejected(candidate, valid_response):
    valid_response["reference_patch"] = (
        "diff --git a/src/click/core.py b/src/click/core.py\n"
        "--- a/src/click/core.py\n"
        "+++ b/src/click/core.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"
    )

    with pytest.raises(TaskGenerationError, match="outside affected_modules"):
        parse_generation_response(
            json.dumps(valid_response),
            candidate["affected_modules"],
        )


def test_unsafe_feature_test_path_is_rejected(candidate, valid_response):
    valid_response["feature_tests"] = {
        "../escape.py": "def test_x(): pass"
    }

    with pytest.raises(TaskGenerationError, match="Unsafe"):
        parse_generation_response(
            json.dumps(valid_response),
            candidate["affected_modules"],
        )


def test_invalid_python_test_is_rejected(candidate, valid_response):
    valid_response["feature_tests"] = {
        "test_types/test_path_extensions.py": "def test_broken(:\n pass"
    }

    with pytest.raises(TaskGenerationError, match="syntax"):
        parse_generation_response(
            json.dumps(valid_response),
            candidate["affected_modules"],
        )


def test_node_id_must_reference_existing_function(candidate, valid_response):
    valid_response["feature_node_ids"][0] = (
        "test_types/test_path_extensions.py::test_does_not_exist"
    )

    with pytest.raises(TaskGenerationError, match="undefined test"):
        parse_generation_response(
            json.dumps(valid_response),
            candidate["affected_modules"],
        )


def test_duplicate_node_ids_are_rejected(candidate, valid_response):
    valid_response["feature_node_ids"][1] = valid_response["feature_node_ids"][0]

    with pytest.raises(TaskGenerationError, match="Duplicate"):
        parse_generation_response(
            json.dumps(valid_response),
            candidate["affected_modules"],
        )


def test_recording_and_replay_are_deterministic(tmp_path):
    class FakeProvider:
        provider_name = "test-provider"
        model_name = "test-model"

        def generate(self, prompt):
            return '{"result": "recorded response"}'

    record_path = tmp_path / "generation.json"
    provider = RecordingProvider(FakeProvider(), record_path)

    prompt = "Generate implementation for CLICK-002."
    original = provider.generate(prompt)

    record = json.loads(record_path.read_text(encoding="utf-8"))

    assert record["provider"] == "test-provider"
    assert record["model"] == "test-model"
    assert record["response"] == original

    replay = ReplayProvider(record_path)

    assert replay.generate(prompt) == original


def test_replay_rejects_different_prompt(tmp_path):
    class FakeProvider:
        def generate(self, prompt):
            return '{"result": "recorded response"}'

    record_path = tmp_path / "generation.json"
    RecordingProvider(FakeProvider(), record_path).generate("original prompt")

    replay = ReplayProvider(record_path)

    with pytest.raises(TaskGenerationError, match="hash mismatch"):
        replay.generate("different prompt")
