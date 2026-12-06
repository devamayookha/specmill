"""Reference implementation and feature-test generation contracts."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol


class TaskGenerationError(ValueError):
    """Raised when generation or generated-artifact validation fails."""


class GenerationProvider(Protocol):
    """Interface implemented by live and replay generation providers."""

    def generate(self, prompt: str) -> str:
        """Generate a textual response from a constrained prompt."""


@dataclass(frozen=True)
class GeneratedImplementation:
    """Validated model-generated implementation and feature tests."""

    reference_patch: str
    feature_tests: Mapping[str, str]
    feature_node_ids: tuple[str, ...]
    implementation_summary: str


def _prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def build_generation_prompt(
    candidate: Mapping[str, Any],
    source_context: Mapping[str, str],
) -> str:
    """Build a constrained code-generation prompt from repository evidence."""

    if not isinstance(candidate, Mapping):
        raise TaskGenerationError("candidate must be a mapping.")

    title = candidate.get("title")
    description = candidate.get("description")

    if not isinstance(title, str) or not title.strip():
        raise TaskGenerationError("Candidate title is missing.")

    if not isinstance(description, str) or not description.strip():
        raise TaskGenerationError("Candidate description is missing.")

    allowed_paths = candidate.get("affected_modules")

    if (
        not isinstance(allowed_paths, list)
        or not allowed_paths
        or not all(isinstance(item, str) and item for item in allowed_paths)
    ):
        raise TaskGenerationError(
            "Candidate must provide non-empty affected_modules."
        )

    if len(allowed_paths) != len(set(allowed_paths)):
        raise TaskGenerationError("affected_modules contains duplicate paths.")

    if not isinstance(source_context, Mapping) or not source_context:
        raise TaskGenerationError("source_context must be a non-empty mapping.")

    if set(source_context) != set(allowed_paths):
        raise TaskGenerationError(
            "source_context must contain exactly the affected source files."
        )

    total_characters = 0

    for path, content in source_context.items():
        if (
            not isinstance(content, str)
            or not content.strip()
            or len(content) > 30000
        ):
            raise TaskGenerationError(f"Invalid or oversized source file: {path}")

        total_characters += len(content)

    if total_characters > 60000:
        raise TaskGenerationError("Combined source context exceeds 60000 characters.")

    criteria = candidate.get("acceptance_criteria", [])
    scenarios = candidate.get("test_scenarios", [])

    if not isinstance(criteria, list) or len(criteria) < 3:
        raise TaskGenerationError(
            "Candidate needs at least three acceptance criteria."
        )

    if not isinstance(scenarios, list) or len(scenarios) < 3:
        raise TaskGenerationError(
            "Candidate needs at least three test scenarios."
        )

    payload = {
        "candidate": dict(candidate),
        "allowed_source_files": dict(source_context),
    }

    return f"""
You are implementing a feature in an existing production Python repository.

TASK:
{title}

FEATURE REQUIREMENTS:
{description}

STRICT RULES:

1. Implement the requested new behaviour, not a bug fix or unrelated refactor.
2. Preserve backward compatibility unless the specification explicitly requires otherwise.
3. Follow the existing architecture and coding conventions.
4. Modify only these permitted implementation files:
{json.dumps(allowed_paths, indent=2)}
5. Do not modify existing upstream tests.
6. Do not invent APIs, dependencies or repository behaviour unsupported by the source.
7. Feature tests must verify externally observable behaviour.
8. Include positive, negative, boundary and relevant interaction cases.
9. Tests must fail against the unmodified repository and pass with your patch.
10. Do not weaken, skip or delete tests.
11. Do not generate regression tests. Regression references are selected separately.
12. Do not output Markdown explanations outside the required JSON.

OUTPUT:

Return ONLY one valid JSON object with this structure:

{{
  "implementation_summary": "Concise explanation of the implemented behaviour",
  "reference_patch": "Complete unified Git diff as a JSON string",
  "feature_tests": {{
    "test_types/test_feature_name.py": "Complete Python test file contents"
  }},
  "feature_node_ids": [
    "test_types/test_feature_name.py::test_first_behaviour",
    "test_types/test_feature_name.py::test_second_behaviour",
    "test_types/test_feature_name.py::test_third_behaviour"
  ]
}}

PATCH REQUIREMENTS:

- Include valid diff --git headers.
- Use correct a/ and b/ paths.
- Include complete hunks and correct line counts.
- Ensure the patch applies to the supplied starting source.
- Do not include changes to tests or generated package infrastructure.

TEST REQUIREMENTS:

- At least three independently meaningful test cases.
- Use pytest.
- Do not rely on network access or external credentials.
- Avoid tests that merely inspect source text or implementation internals.
- Every node ID must refer to a test function actually defined in its file.
- Use only the supplied repository source context.

SOURCE CONTEXT FORMAT:

- A context value may be a complete source file or a set of targeted source excerpts.
- In excerpted files, lines labelled ORIGINAL SOURCE LINES are exact lines from the pinned repository baseline.
- Excerpt labels and API-outline sections are metadata, not source code. Never copy them into the patch.
- Use the original repository-relative file paths in unified-diff headers.
- Use the source excerpts to understand the implementation and preserve exact surrounding lines in patch hunks.
- Do not assume omitted parts of a large module are available or invent their contents.

CANDIDATE AND SOURCE EVIDENCE:

{json.dumps(payload, indent=2, ensure_ascii=False)}
""".strip()


def _safe_relative_path(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or value.startswith("/")
    ):
        raise TaskGenerationError(f"Invalid {label} path: {value!r}")

    path = PurePosixPath(value)

    if (
        path.is_absolute()
        or any(part in ("", ".", "..") for part in path.parts)
        or path.as_posix() != value
    ):
        raise TaskGenerationError(f"Unsafe {label} path: {value!r}")

    return value


def _patch_paths(patch: str) -> set[str]:
    """Extract repository-relative paths from unified Git diff headers."""

    if not isinstance(patch, str) or not patch.strip():
        raise TaskGenerationError("Reference patch is empty.")

    if "diff --git " not in patch:
        raise TaskGenerationError("Reference patch lacks Git diff headers.")

    paths: set[str] = set()

    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            paths.add(_safe_relative_path(line[6:], "patch"))
        elif line.startswith("--- a/"):
            paths.add(_safe_relative_path(line[6:], "patch"))

    if not paths:
        raise TaskGenerationError("Reference patch contains no changed files.")

    return paths


def parse_generation_response(
    response: str,
    allowed_paths: list[str],
) -> GeneratedImplementation:
    """Parse and strictly validate generated implementation artifacts."""

    if not isinstance(response, str) or not response.strip():
        raise TaskGenerationError("Provider returned an empty response.")

    text = response.strip()

    if text.startswith("```"):
        match = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if not match:
            raise TaskGenerationError("Invalid Markdown JSON wrapper.")
        text = match.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TaskGenerationError(
            f"Provider did not return valid JSON: {exc}"
        ) from exc

    if not isinstance(data, Mapping):
        raise TaskGenerationError("Provider response must be a JSON object.")

    summary = data.get("implementation_summary")
    patch = data.get("reference_patch")
    tests = data.get("feature_tests")
    node_ids = data.get("feature_node_ids")

    if not isinstance(summary, str) or not summary.strip():
        raise TaskGenerationError("Missing implementation_summary.")

    if not isinstance(tests, Mapping) or not tests:
        raise TaskGenerationError("feature_tests must be a non-empty mapping.")

    if not isinstance(node_ids, list) or len(node_ids) < 3:
        raise TaskGenerationError(
            "At least three feature_node_ids are required."
        )

    permitted = {
        _safe_relative_path(path, "allowed source")
        for path in allowed_paths
    }

    changed_paths = _patch_paths(patch)

    if not changed_paths.issubset(permitted):
        raise TaskGenerationError(
            "Patch modifies files outside affected_modules: "
            + ", ".join(sorted(changed_paths - permitted))
        )

    validated_tests: dict[str, str] = {}

    for raw_path, content in tests.items():
        path = _safe_relative_path(raw_path, "feature test")

        if (
            not path.endswith(".py")
            or not PurePosixPath(path).name.startswith("test_")
            or "__pycache__" in PurePosixPath(path).parts
        ):
            raise TaskGenerationError(
                f"Invalid feature test filename: {path}"
            )

        if not isinstance(content, str) or not content.strip():
            raise TaskGenerationError(
                f"Feature test file is empty: {path}"
            )

        try:
            tree = ast.parse(content, filename=path)
        except SyntaxError as exc:
            raise TaskGenerationError(
                f"Invalid Python syntax in {path}: {exc}"
            ) from exc

        function_names = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        if not any(name.startswith("test_") for name in function_names):
            raise TaskGenerationError(
                f"No pytest test functions found in {path}."
            )

        validated_tests[path] = content

    if len(node_ids) != len(set(node_ids)):
        raise TaskGenerationError("Duplicate feature node IDs.")

    for node_id in node_ids:
        if not isinstance(node_id, str) or "::" not in node_id:
            raise TaskGenerationError(
                f"Invalid feature pytest node ID: {node_id!r}"
            )

        path, test_name = node_id.split("::", 1)
        test_name = test_name.split("[", 1)[0]

        if path not in validated_tests:
            raise TaskGenerationError(
                f"Feature node ID references missing test file: {path}"
            )

        try:
            tree = ast.parse(validated_tests[path])
        except SyntaxError as exc:
            raise TaskGenerationError(
                f"Invalid Python syntax in {path}: {exc}"
            ) from exc

        function_names = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        if test_name not in function_names:
            raise TaskGenerationError(
                f"Feature node ID references undefined test: {node_id}"
            )

    return GeneratedImplementation(
        reference_patch=patch,
        feature_tests=validated_tests,
        feature_node_ids=tuple(node_ids),
        implementation_summary=summary.strip(),
    )


def generate_implementation(
    provider: GenerationProvider,
    candidate: Mapping[str, Any],
    source_context: Mapping[str, str],
) -> GeneratedImplementation:
    """Generate and validate one implementation using an injected provider."""

    prompt = build_generation_prompt(candidate, source_context)

    try:
        response = provider.generate(prompt)
    except Exception as exc:
        raise TaskGenerationError(
            f"Implementation provider failed: {exc}"
        ) from exc

    return parse_generation_response(
        response=response,
        allowed_paths=list(source_context),
    )


class RecordingProvider:
    """Record a provider response for reproducible generation."""

    def __init__(self, provider: GenerationProvider, record_path: str | Path):
        self.provider = provider
        self.record_path = Path(record_path)
        self.provider_name = getattr(provider, "provider_name", type(provider).__name__)
        self.model_name = getattr(provider, "model_name", "unspecified")

    def generate(self, prompt: str) -> str:
        response = self.provider.generate(prompt)

        record = {
            "schema_version": "1.0",
            "provider": self.provider_name,
            "model": self.model_name,
            "prompt_sha256": _prompt_hash(prompt),
            "prompt": prompt,
            "response": response,
        }

        self.record_path.parent.mkdir(parents=True, exist_ok=True)

        fd, temporary_name = tempfile.mkstemp(
            prefix=".generation-",
            suffix=".json",
            dir=self.record_path.parent,
        )
        os.close(fd)

        temporary = Path(temporary_name)

        try:
            temporary.write_text(
                json.dumps(record, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(temporary, self.record_path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

        return response


class ReplayProvider:
    """Replay a recorded response only for its exact original prompt."""

    def __init__(self, record_path: str | Path):
        self.record_path = Path(record_path)
        self.record = json.loads(
            self.record_path.read_text(encoding="utf-8-sig")
        )

        if not isinstance(self.record, Mapping):
            raise TaskGenerationError("Generation record must be a JSON object.")

    def generate(self, prompt: str) -> str:
        expected_hash = self.record.get("prompt_sha256")

        if expected_hash != _prompt_hash(prompt):
            raise TaskGenerationError(
                "Replay prompt hash mismatch; refusing to reuse "
                "a response generated for different repository evidence."
            )

        response = self.record.get("response")

        if not isinstance(response, str) or not response.strip():
            raise TaskGenerationError("Recorded provider response is invalid.")

        return response
