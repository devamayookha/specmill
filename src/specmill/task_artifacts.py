"""Validated input contract for generated software-development tasks."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from urllib.parse import urlparse


class TaskArtifactError(ValueError):
    """Raised when generated task artifacts are incomplete or invalid."""


@dataclass(frozen=True)
class TaskArtifacts:
    """Complete task-specific artifacts required by the Harbor packager."""

    task_id: str
    title: str
    instruction: str
    repository_url: str
    base_commit: str
    reference_patch: str
    feature_tests: Mapping[str, str]
    regression_tests: Mapping[str, str]
    fail_to_pass: Sequence[str]
    pass_to_pass: Sequence[str]
    support_files: Mapping[str, str] = field(default_factory=dict)
    authors: Sequence[str] = field(default_factory=tuple)
    keywords: Sequence[str] = field(default_factory=tuple)

    def validate(self) -> None:
        """Validate metadata, patch, test files and both test manifests."""

        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", self.task_id):
            raise TaskArtifactError("task_id must be a lowercase hyphenated slug.")

        for name, value in (
            ("title", self.title),
            ("instruction", self.instruction),
            ("reference_patch", self.reference_patch),
        ):
            if not isinstance(value, str) or not value.strip():
                raise TaskArtifactError(f"{name} must be a non-empty string.")

        parsed_url = urlparse(self.repository_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise TaskArtifactError("repository_url must be a valid HTTPS URL.")

        if not re.fullmatch(r"[0-9a-fA-F]{40}", self.base_commit):
            raise TaskArtifactError("base_commit must be a full 40-character SHA.")

        if "diff --git " not in self.reference_patch:
            raise TaskArtifactError(
                "reference_patch must be a Git unified diff containing "
                "'diff --git' headers."
            )

        if not isinstance(self.feature_tests, Mapping) or not self.feature_tests:
            raise TaskArtifactError("feature_tests must be a non-empty mapping.")

        if not isinstance(self.regression_tests, Mapping) or not self.regression_tests:
            raise TaskArtifactError("regression_tests must be a non-empty mapping.")

        if not isinstance(self.support_files, Mapping):
            raise TaskArtifactError("support_files must be a mapping.")

        for label, manifest in (
            ("fail_to_pass", self.fail_to_pass),
            ("pass_to_pass", self.pass_to_pass),
        ):
            if not isinstance(manifest, Sequence) or isinstance(manifest, (str, bytes)):
                raise TaskArtifactError(
                    f"{label} must be a sequence of pytest node IDs."
                )
            if not all(isinstance(item, str) for item in manifest):
                raise TaskArtifactError(
                    f"Every {label} entry must be a non-empty string."
                )

        if set(self.fail_to_pass) & set(self.pass_to_pass):
            raise TaskArtifactError(
                "Feature and regression manifests must not overlap."
            )

        feature_paths = self._validate_file_mapping(
            self.feature_tests, "feature_tests"
        )
        regression_paths = self._validate_file_mapping(
            self.regression_tests, "regression_tests"
        )
        support_paths = self._validate_file_mapping(
            self.support_files, "support_files"
        )

        if feature_paths & regression_paths:
            raise TaskArtifactError(
                "A test file cannot be both a feature test and a regression test."
            )

        if (feature_paths | regression_paths) & support_paths:
            raise TaskArtifactError(
                "A support file cannot overwrite a feature or regression test."
            )

        self._validate_manifest(
            self.fail_to_pass, feature_paths, "fail_to_pass"
        )
        self._validate_manifest(
            self.pass_to_pass, regression_paths, "pass_to_pass"
        )

        if set(self.fail_to_pass) & set(self.pass_to_pass):
            raise TaskArtifactError(
                "Feature and regression manifests must not overlap."
            )

        for label, values in (
            ("authors", self.authors),
            ("keywords", self.keywords),
        ):
            if not isinstance(values, Sequence) or isinstance(values, str):
                raise TaskArtifactError(f"{label} must be a sequence of strings.")
            if not all(isinstance(item, str) and item.strip() for item in values):
                raise TaskArtifactError(
                    f"Every {label} entry must be a non-empty string."
                )

    @staticmethod
    def _validate_file_mapping(
        files: Mapping[str, str], label: str
    ) -> set[str]:
        """Validate safe, textual paths beneath the tests directory."""

        paths: set[str] = set()

        for raw_path, content in files.items():
            if not isinstance(raw_path, str) or not raw_path:
                raise TaskArtifactError(f"{label} contains an invalid file path.")

            if "\\" in raw_path or raw_path.startswith("/"):
                raise TaskArtifactError(
                    f"{label} path must use safe relative POSIX syntax: {raw_path}"
                )

            path = PurePosixPath(raw_path)

            if (
                path.is_absolute()
                or any(part in ("", ".", "..") for part in path.parts)
                or "__pycache__" in path.parts
                or path.suffix == ".pyc"
            ):
                raise TaskArtifactError(f"Unsafe {label} path: {raw_path}")

            if path.as_posix() != raw_path:
                raise TaskArtifactError(
                    f"{label} path is not in canonical POSIX form: {raw_path}"
                )

            if path.name in {
                "Dockerfile",
                "run_tests.py",
                "test.sh",
                "fail_to_pass.json",
                "pass_to_pass.json",
            }:
                raise TaskArtifactError(
                    f"{label} cannot overwrite packager-managed file: {raw_path}"
                )

            if not isinstance(content, str) or not content.strip():
                raise TaskArtifactError(
                    f"{label} file must contain non-empty text: {raw_path}"
                )

            paths.add(raw_path)

        return paths

    @staticmethod
    def _validate_manifest(
        manifest: Sequence[str],
        available_paths: set[str],
        label: str,
    ) -> None:
        """Ensure every pytest node ID refers to a supplied test file."""

        if not isinstance(manifest, Sequence) or isinstance(manifest, (str, bytes)):
            raise TaskArtifactError(
                f"{label} must be a sequence of pytest node IDs."
            )

        if not manifest:
            raise TaskArtifactError(f"{label} cannot be empty.")

        if not all(isinstance(item, str) and item.strip() for item in manifest):
            raise TaskArtifactError(
                f"Every {label} entry must be a non-empty string."
            )

        if len(manifest) != len(set(manifest)):
            raise TaskArtifactError(f"{label} contains duplicate node IDs.")

        for node_id in manifest:
            if "::" not in node_id:
                raise TaskArtifactError(
                    f"Invalid pytest node ID in {label}: {node_id!r}"
                )

            relative_path, test_name = node_id.split("::", 1)

            if relative_path not in available_paths:
                raise TaskArtifactError(
                    f"{label} references a file not supplied for that category: "
                    f"{relative_path}"
                )

            if not test_name.strip():
                raise TaskArtifactError(
                    f"{label} contains an empty test name: {node_id}"
                )
