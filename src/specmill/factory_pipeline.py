"""End-to-end automated feature-task factory."""

from __future__ import annotations

import ast
import json
import re

from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from specmill.absence_verification import verify_candidate_absences
from specmill.adapters.python import PythonRepositoryAdapter
from specmill.baseline import run_baseline
from specmill.capabilities import build_capability_inventory
from specmill.feature_discovery import (
    build_discovery_context,
    evaluate_feature_candidates,
)
from specmill.harbor_validation import validate_harbor_task
from specmill.proposal_generation import generate_feature_proposals
from specmill.regression_selection import select_regression_tests
from specmill.repository import verify_repository
from specmill.task_artifacts import TaskArtifacts
from specmill.task_generation import (
    RecordingProvider,
    generate_implementation,
)
from specmill.task_packager import build_harbor_task
from specmill.task_validation import validate_generated_implementation


class FactoryPipelineError(RuntimeError):
    """Raised when factory orchestration cannot safely continue."""


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return value or "generated-feature"


def _parse_model_json(response: str, label: str) -> dict[str, Any]:
    if not isinstance(response, str) or not response.strip():
        raise FactoryPipelineError(f"{label} returned an empty response.")

    text = response.strip()

    if text.startswith("```"):
        match = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if not match:
            raise FactoryPipelineError(f"{label} returned invalid Markdown JSON.")
        text = match.group(1).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FactoryPipelineError(
            f"{label} returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise FactoryPipelineError(f"{label} response must be a JSON object.")

    return data


def screen_candidate_distinctness(
    provider: Any,
    candidates: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Screen candidates for semantic overlap using a comparative model review."""

    if len(candidates) < 2:
        raise FactoryPipelineError(
            "At least two candidates are required for distinctness screening."
        )

    compact = [
        {
            "id": item.get("id"),
            "title": item.get("title"),
            "description": item.get("description"),
            "user_benefit": item.get("user_benefit"),
            "behaviour_signature": item.get("behaviour_signature"),
            "affected_modules": item.get("affected_modules"),
            "related_symbols": item.get("related_symbols"),
        }
        for item in candidates
    ]

    prompt = f"""
Compare these proposed software features by their actual externally
observable behaviour, not by titles or wording.

Mark a candidate "distinct" only if its core capability is materially
different from every other candidate.

Mark it "overlap" if it is essentially another candidate under a
different name, a minor variant, or dependent on the same capability.

Candidates affecting the same source module can still be distinct.

Return ONLY JSON:
{{
  "decisions": [
    {{
      "candidate_id": "AUTO-001",
      "status": "distinct",
      "overlaps_with": [],
      "reason": "Explain the behavioural distinction."
    }}
  ]
}}

Every supplied ID must appear exactly once.
Allowed statuses: distinct, overlap.
An overlap decision must list at least one other supplied ID.
A distinct decision must have an empty overlaps_with list.
Do not claim mathematical proof of novelty.

CANDIDATES:
{json.dumps(compact, indent=2, ensure_ascii=False)}
""".strip()

    try:
        response = provider.generate(prompt)
    except Exception as exc:
        raise FactoryPipelineError(
            f"Distinctness screening failed: {type(exc).__name__}: {exc}"
        ) from exc

    data = _parse_model_json(response, "Distinctness screening")
    records = data.get("decisions")

    if not isinstance(records, list):
        raise FactoryPipelineError("Distinctness response has no decisions list.")

    expected = {item["id"] for item in candidates}
    observed = {}

    for item in records:
        if not isinstance(item, Mapping):
            raise FactoryPipelineError("Distinctness decisions must be objects.")

        candidate_id = item.get("candidate_id")
        status = item.get("status")
        reason = item.get("reason")
        overlaps = item.get("overlaps_with")

        if candidate_id not in expected or candidate_id in observed:
            raise FactoryPipelineError(
                f"Unknown or duplicated distinctness ID: {candidate_id!r}"
            )

        if status not in {"distinct", "overlap"}:
            raise FactoryPipelineError(f"Invalid distinctness status: {status!r}")

        if not isinstance(reason, str) or not reason.strip():
            raise FactoryPipelineError(
                f"Missing distinctness reasoning for {candidate_id}."
            )

        if (
            not isinstance(overlaps, list)
            or not all(
                isinstance(value, str)
                and value in expected
                and value != candidate_id
                for value in overlaps
            )
        ):
            raise FactoryPipelineError(
                f"Invalid overlaps_with for {candidate_id}."
            )

        if status == "distinct" and overlaps:
            raise FactoryPipelineError(
                f"{candidate_id} is distinct but lists overlaps."
            )

        if status == "overlap" and not overlaps:
            raise FactoryPipelineError(
                f"{candidate_id} is overlapping but lists no related ID."
            )

        observed[candidate_id] = {
            "candidate_id": candidate_id,
            "status": status,
            "overlaps_with": overlaps,
            "reason": reason.strip(),
        }

    if set(observed) != expected:
        raise FactoryPipelineError(
            f"Distinctness response omitted IDs: {sorted(expected - set(observed))}"
        )

    decisions = [observed[item["id"]] for item in candidates]

    # Reject both sides of a relationship if either decision identifies
    # a semantic overlap. A one-sided model disagreement cannot qualify it.
    overlapping_ids = set()

    for decision in decisions:
        if decision["status"] == "overlap":
            overlapping_ids.add(decision["candidate_id"])
            overlapping_ids.update(decision["overlaps_with"])

    for decision in decisions:
        if decision["candidate_id"] in overlapping_ids:
            decision["status"] = "overlap"

    return {
        "method": "model_comparative_semantic_screen",
        "semantic_distinctness_proven": False,
        "human_review_required": True,
        "decisions": decisions,
    }


def _resolve_source_path(
    repository: Path,
    analysis: Mapping[str, Any],
    module_reference: str,
) -> str:
    package_root = Path(analysis["package_root"]).resolve()

    try:
        source_anchor = package_root.parent.relative_to(repository)
    except ValueError as exc:
        raise FactoryPipelineError(
            "Analysed package is outside the verified repository."
        ) from exc

    matches = []

    for module in analysis.get("modules", []):
        if not isinstance(module, Mapping):
            continue

        if (
            module_reference == module.get("path")
            or module_reference == module.get("module")
        ):
            value = module.get("path")
            if isinstance(value, str) and value:
                matches.append(value)

    if len(matches) != 1:
        raise FactoryPipelineError(
            f"Cannot uniquely resolve module reference: {module_reference}"
        )

    relative = (source_anchor / PurePosixPath(matches[0])).as_posix()
    target = (repository / PurePosixPath(relative)).resolve()

    if not target.is_relative_to(repository) or not target.is_file():
        raise FactoryPipelineError(f"Unsafe or missing source file: {relative}")

    return relative


def _source_node_span(node: ast.AST) -> tuple[int, int]:
    """Return the original source line span, including decorators."""
    starts = [getattr(node, "lineno", 1)]
    starts.extend(
        getattr(item, "lineno", starts[0])
        for item in getattr(node, "decorator_list", [])
    )
    return min(starts), getattr(node, "end_lineno", starts[0])


def _merge_source_spans(
    spans: list[tuple[int, int, str]],
) -> list[tuple[int, int, list[str]]]:
    """Merge overlapping source spans so class/method text is never duplicated."""
    if not spans:
        return []

    ordered = sorted(spans, key=lambda item: (item[0], item[1]))
    merged: list[tuple[int, int, list[str]]] = []

    for first, last, label in ordered:
        if merged and first <= merged[-1][1] + 1:
            old_first, old_last, labels = merged[-1]
            merged[-1] = (old_first, max(old_last, last), [*labels, label])
        else:
            merged.append((first, last, [label]))

    return merged


def _build_large_module_excerpt(
    relative: str,
    content: str,
    module_info: Mapping[str, Any],
    analysis: Mapping[str, Any],
    candidate: Mapping[str, Any],
) -> str:
    """Build exact, line-addressable excerpts for a source module over the context limit."""
    try:
        tree = ast.parse(content, filename=relative)
    except SyntaxError as exc:
        raise FactoryPipelineError(
            f"Cannot safely extract source context from {relative}: {exc}"
        ) from exc

    lines = content.splitlines()
    package_name = analysis.get("package_name")
    module_name = module_info.get("module")
    if not isinstance(package_name, str) or not isinstance(module_name, str):
        raise FactoryPipelineError(
            f"Repository analysis lacks package/module identity for {relative}."
        )

    if module_name == package_name or module_name.startswith(f"{package_name}."):
        qualified_module = module_name
    else:
        qualified_module = (
            f"{package_name}.{module_name}" if module_name else package_name
        )
    related = candidate.get("related_symbols", [])
    if not isinstance(related, list):
        raise FactoryPipelineError("Candidate related_symbols must be a list.")

    class_nodes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    }
    function_nodes = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    selected_classes: dict[str, ast.ClassDef] = {}
    selected_methods: dict[str, set[str]] = {}
    selected_functions: dict[str, ast.AST] = {}

    def add_qualified_symbol(value: str) -> None:
        prefix = qualified_module + "."
        if not value.startswith(prefix):
            return
        tail = value[len(prefix):]
        parts = tail.split(".")

        if len(parts) == 1:
            name = parts[0]
            if name in class_nodes:
                selected_classes[name] = class_nodes[name]
            elif name in function_nodes:
                selected_functions[name] = function_nodes[name]
        elif len(parts) == 2 and parts[0] in class_nodes:
            class_name, method_name = parts
            selected_classes[class_name] = class_nodes[class_name]
            selected_methods.setdefault(class_name, set()).add(method_name)

    for value in related:
        if isinstance(value, str):
            add_qualified_symbol(value)

    # A constructor absence probe means the proposed new keyword belongs on
    # this class's __init__, even when the model omitted __init__ from related_symbols.
    probes = candidate.get("absence_probes", [])
    if isinstance(probes, list):
        for probe in probes:
            if not isinstance(probe, Mapping):
                continue
            if probe.get("module") != qualified_module:
                continue
            symbol = probe.get("symbol")
            if isinstance(symbol, str) and symbol in class_nodes:
                selected_classes[symbol] = class_nodes[symbol]
                selected_methods.setdefault(symbol, set()).add("__init__")

    if not selected_classes and not selected_functions:
        raise FactoryPipelineError(
            f"No candidate-related source symbols could be resolved in {relative}."
        )

    spans: list[tuple[int, int, str]] = []
    outline_parts: list[str] = []

    # Imports are included as exact source because new parameters/helpers often
    # need to follow the module's existing import conventions.
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            first, last = _source_node_span(node)
            spans.append((first, last, "module imports"))

    # Small classes are included in full. Large classes contribute their exact
    # declaration, requested methods and probed constructor, plus a separate
    # non-patchable method-signature outline.
    full_class_character_limit = 18000

    for class_name, class_node in selected_classes.items():
        class_first, class_last = _source_node_span(class_node)
        class_text = "\n".join(lines[class_first - 1:class_last])
        class_method_nodes = {
            node.name: node
            for node in class_node.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        if len(class_text) <= full_class_character_limit:
            spans.append((class_first, class_last, f"class {class_name}"))
            continue

        # Preserve the original class declaration/decorators, not the entire
        # oversized class body.
        first_body_line = min(
            (getattr(item, "lineno", class_first + 1) for item in class_node.body),
            default=class_first + 1,
        )
        header_last = max(class_first, first_body_line - 1)
        spans.append((class_first, header_last, f"class declaration {class_name}"))

        requested_methods = selected_methods.get(class_name, set())
        for method_name in sorted(requested_methods):
            method_node = class_method_nodes.get(method_name)
            if method_node is None:
                if method_name == "__init__":
                    # A constructor probe may target a class that inherits its
                    # constructor. Do not reject it before generation can add one.
                    outline_parts.append(
                        f"# {qualified_module}.{class_name} has no explicit "
                        "__init__ in this source class; its constructor is inherited."
                    )
                    continue
                raise FactoryPipelineError(
                    f"Related method {qualified_module}.{class_name}.{method_name} "
                    f"was not found in {relative}."
                )
            first, last = _source_node_span(method_node)
            spans.append((first, last, f"{class_name}.{method_name}"))

        # Include a compact navigation outline for the remaining methods. It is
        # explicitly marked as metadata, not source text for copying into a patch.
        outline_parts.append(
            f"# API outline only for {qualified_module}.{class_name}; "
            "not patchable source."
        )
        for method_name, method_node in sorted(class_method_nodes.items()):
            first, _ = _source_node_span(method_node)
            body_first = min(
                (getattr(item, "lineno", first + 1) for item in method_node.body),
                default=first + 1,
            )
            signature_last = max(first, body_first - 1)
            signature = "\n".join(lines[first - 1:signature_last])
            outline_parts.append(signature)
            outline_parts.append("    ...  # outline placeholder; not original source")

    for function_name, function_node in selected_functions.items():
        first, last = _source_node_span(function_node)
        spans.append((first, last, f"function {function_name}"))

    excerpts = []
    for first, last, labels in _merge_source_spans(spans):
        excerpt = "\n".join(lines[first - 1:last])
        excerpts.append(
            f"# [ORIGINAL SOURCE LINES {first}-{last}; label is metadata only]\n"
            f"{excerpt}"
        )

    sections = [
        f"# Targeted source context for {relative}",
        "# Excerpt labels are metadata; only the source lines beneath them are original.",
        *excerpts,
    ]
    if outline_parts:
        sections.extend([
            "\n# BEGIN API OUTLINE (metadata only; not source text for patches)",
            *outline_parts,
            "# END API OUTLINE",
        ])

    result = "\n\n".join(sections)
    if not result.strip():
        raise FactoryPipelineError(f"No usable source excerpts were extracted from {relative}.")
    return result


def _build_source_context(
    repository: Path,
    analysis: Mapping[str, Any],
    candidate: Mapping[str, Any],
) -> tuple[dict[str, str], list[str]]:
    """Build bounded full-file or symbol-targeted source context for one candidate."""
    references = candidate.get("affected_modules")

    if not isinstance(references, list) or not references:
        raise FactoryPipelineError("Candidate has no affected modules.")

    paths = []
    for reference in references:
        if not isinstance(reference, str):
            raise FactoryPipelineError("Affected module references must be strings.")
        path = _resolve_source_path(repository, analysis, reference)
        if path not in paths:
            paths.append(path)

    package_root = Path(analysis["package_root"]).resolve()
    try:
        source_anchor = package_root.parent.relative_to(repository).as_posix()
    except ValueError as exc:
        raise FactoryPipelineError(
            "Analysed package is outside the verified repository."
        ) from exc

    modules_by_path = {}
    for item in analysis.get("modules", []):
        if not isinstance(item, Mapping) or not isinstance(item.get("path"), str):
            continue
        resolved_relative = (
            PurePosixPath(source_anchor) / PurePosixPath(item["path"])
        ).as_posix()
        modules_by_path[resolved_relative] = item

    context: dict[str, str] = {}
    per_file_limit = 30000
    combined_limit = 60000

    for relative in paths:
        source_path = repository / PurePosixPath(relative)
        content = source_path.read_text(encoding="utf-8")
        if not content.strip():
            raise FactoryPipelineError(f"Empty source file: {relative}")

        if len(content) <= per_file_limit:
            context[relative] = content
        else:
            module_info = modules_by_path.get(relative)
            if module_info is None:
                raise FactoryPipelineError(
                    f"No module metadata is available to extract targeted context from {relative}."
                )
            context[relative] = _build_large_module_excerpt(
                relative=relative,
                content=content,
                module_info=module_info,
                analysis=analysis,
                candidate=candidate,
            )

        if len(context[relative]) > per_file_limit:
            raise FactoryPipelineError(
                f"Targeted source context for {relative} exceeds the "
                f"{per_file_limit}-character per-file limit "
                f"({len(context[relative]):,} characters)."
            )

    total_characters = sum(len(value) for value in context.values())
    if total_characters > combined_limit:
        raise FactoryPipelineError(
            "Targeted source context exceeds the "
            f"{combined_limit}-character combined limit "
            f"({total_characters:,} characters)."
        )

    return context, paths


def _build_instruction(candidate: Mapping[str, Any]) -> str:
    criteria = "\n".join(
        f"- {value}" for value in candidate["acceptance_criteria"]
    )
    scenarios = "\n".join(
        f"- {value}" for value in candidate["test_scenarios"]
    )

    return f"""# {candidate["title"]}

## Objective

{candidate["description"]}

## User or developer benefit

{candidate["user_benefit"]}

## Acceptance criteria

{criteria}

## Required behavioural scenarios

{scenarios}

## Implementation requirements

- Implement a new feature, not a bug fix or unrelated refactor.
- Preserve backward compatibility.
- Follow existing repository conventions.
- Do not weaken, skip, or delete existing tests.
- Satisfy the feature tests and preserve selected regression tests.
"""


def _package_node_ids(node_ids: list[str] | tuple[str, ...]) -> list[str]:
    result = []

    for node_id in node_ids:
        if "::" not in node_id:
            raise FactoryPipelineError(f"Invalid pytest node ID: {node_id}")

        path, test_name = node_id.split("::", 1)

        if not path.startswith("tests/"):
            raise FactoryPipelineError(
                f"Expected repository test-root path: {node_id}"
            )

        result.append(f"{path.removeprefix('tests/')}::{test_name}")

    return result


def _absence_report_passes(
    report: Mapping[str, Any],
    probes: list[Mapping[str, Any]],
) -> bool:
    """Validate every allowlisted probe against its exact expected result."""

    if not isinstance(report, Mapping) or not isinstance(probes, list) or not probes:
        return False

    if (
        report.get("schema_version") != "1.1"
        or report.get("verification_method") != "allowlisted_isolated_runtime_probes"
        or report.get("behavioural_novelty_claim") is not False
    ):
        return False

    summary = report.get("summary")
    results = report.get("results")
    if not isinstance(summary, Mapping) or not isinstance(results, list):
        return False

    required_summary_counts = {
        "total_probes",
        "absent_at_constructor_api",
        "keyword_accepted",
        "absent_parameter",
        "parameter_present",
        "absent_template_token",
        "template_token_present",
        "inconclusive",
        "other_results",
    }
    if not required_summary_counts.issubset(summary):
        return False

    expected_by_id: dict[str, Mapping[str, Any]] = {}
    for probe in probes:
        if not isinstance(probe, Mapping):
            return False
        probe_id = probe.get("id")
        if not isinstance(probe_id, str) or not probe_id or probe_id in expected_by_id:
            return False
        if not all(
            isinstance(probe.get(field), str) and probe.get(field)
            for field in ("module", "symbol")
        ):
            return False
        expected_by_id[probe_id] = probe

    if len(results) != len(expected_by_id):
        return False

    expected_success = {
        "constructor_keyword": (
            "absent_at_constructor_api",
            "constructor_api_only",
        ),
        "method_signature_parameter": (
            "absent_parameter",
            "method_signature_only",
        ),
        "callable_signature_parameter": (
            "absent_parameter",
            "callable_signature_only",
        ),
        "format_template_token": (
            "absent_template_token",
            "allowlisted_formatter_token",
        ),
    }

    observed_by_id: dict[str, Mapping[str, Any]] = {}
    for result in results:
        if not isinstance(result, Mapping):
            return False

        probe_id = result.get("candidate_id")
        if (
            not isinstance(probe_id, str)
            or probe_id not in expected_by_id
            or probe_id in observed_by_id
        ):
            return False

        probe = expected_by_id[probe_id]
        probe_type = probe.get("probe_type", "constructor_keyword")
        if (
            not isinstance(probe_type, str)
            or probe_type not in expected_success
        ):
            return False

        if (
            result.get("probe_type") != probe_type
            or result.get("module") != probe.get("module")
            or result.get("symbol") != probe.get("symbol")
        ):
            return False

        expected_status, expected_scope = expected_success[probe_type]
        if (
            result.get("status") != expected_status
            or result.get("scope") != expected_scope
            or type(result.get("return_code")) is not int
            or result.get("return_code") != 0
            or result.get("behavioural_novelty_proven") is not False
        ):
            return False

        if probe_type == "constructor_keyword":
            if result.get("keyword") != probe.get("keyword"):
                return False
        elif probe_type == "method_signature_parameter":
            if (
                result.get("method") != probe.get("method")
                or result.get("parameter") != probe.get("parameter")
            ):
                return False
        elif probe_type == "callable_signature_parameter":
            if result.get("parameter") != probe.get("parameter"):
                return False
        elif probe_type == "format_template_token":
            if (
                result.get("probe_key") != probe.get("probe_key")
                or result.get("method") != probe.get("method")
                or result.get("template") != probe.get("template")
            ):
                return False

        observed_by_id[probe_id] = result

    if set(observed_by_id) != set(expected_by_id):
        return False

    counts = {
        "total_probes": len(results),
        "absent_at_constructor_api": sum(
            item.get("status") == "absent_at_constructor_api" for item in results
        ),
        "keyword_accepted": sum(
            item.get("status") == "keyword_accepted" for item in results
        ),
        "absent_parameter": sum(
            item.get("status") == "absent_parameter" for item in results
        ),
        "parameter_present": sum(
            item.get("status") == "parameter_present" for item in results
        ),
        "absent_template_token": sum(
            item.get("status") == "absent_template_token" for item in results
        ),
        "template_token_present": sum(
            item.get("status") == "template_token_present" for item in results
        ),
        "inconclusive": sum(
            item.get("status") in {
                "inconclusive",
                "inconclusive_variadic_kwargs",
            }
            for item in results
        ),
        "other_results": sum(
            item.get("status") not in {
                "absent_at_constructor_api",
                "keyword_accepted",
                "absent_parameter",
                "parameter_present",
                "absent_template_token",
                "template_token_present",
                "inconclusive",
                "inconclusive_variadic_kwargs",
            }
            for item in results
        ),
    }

    return all(
        type(summary.get(key)) is int and summary.get(key) == value
        for key, value in counts.items()
    )


def _record_candidate(
    path: Path,
    candidate_results: list[dict[str, Any]],
    qualified: list[dict[str, Any]],
) -> None:
    _write_json(path / "candidate-results.json", candidate_results)
    _write_json(path / "qualified-tasks.json", qualified)


def run_factory_pipeline(
    repository_path: str | Path,
    base_commit: str,
    expected_remote: str,
    output_dir: str | Path,
    provider: Any,
    target_count: int = 5,
    candidate_count: int = 15,
    timeout_seconds: int = 1800,
    harbor_timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Generate, validate, package, and Harbor-qualify feature task packages."""

    if not 1 <= target_count <= 10:
        raise FactoryPipelineError("target_count must be between 1 and 10.")

    if not target_count <= candidate_count <= 30:
        raise FactoryPipelineError(
            "candidate_count must be between target_count and 30."
        )

    repository = Path(repository_path).expanduser().resolve()
    output = Path(output_dir).expanduser().resolve()

    try:
        verification = verify_repository(
            repository_path=repository,
            base_commit=base_commit,
            expected_remote=expected_remote,
        )
    except Exception as exc:
        raise FactoryPipelineError(
            f"Repository verification failed: {exc}"
        ) from exc

    try:
        output.relative_to(verification.root)
    except ValueError:
        pass
    else:
        raise FactoryPipelineError(
            "Factory output must be outside the target repository."
        )

    if output.exists() and (
        not output.is_dir() or any(output.iterdir())
    ):
        raise FactoryPipelineError(
            f"Output must be a new or empty directory: {output}"
        )

    output.mkdir(parents=True, exist_ok=True)

    records_dir = output / "generation-records"
    candidate_evidence = output / "candidate-evidence"
    tasks_dir = output / "tasks"
    harbor_dir = output / "harbor-evidence"

    for directory in (records_dir, candidate_evidence, tasks_dir, harbor_dir):
        directory.mkdir(parents=True, exist_ok=True)

    repository_evidence = {
        "name": verification.root.name,
        "root": str(verification.root),
        "remote": verification.origin_url,
        "base_commit": verification.base_commit,
        "head_commit": verification.head_commit,
        "working_tree_clean": verification.working_tree_clean,
    }
    _write_json(output / "repository-verification.json", repository_evidence)

    baseline = run_baseline(
        repository_path=verification.root,
        base_commit=verification.base_commit,
        output_dir=output / "baseline",
        expected_remote=expected_remote,
        timeout_seconds=timeout_seconds,
    )
    _write_json(output / "baseline-report.json", baseline.__dict__)

    if baseline.status != "PASS" or not baseline.repository_clean_after:
        raise FactoryPipelineError(
            f"Repository baseline failed: {baseline.status}"
        )

    analysis_object = PythonRepositoryAdapter().analyze(verification.root)
    analysis = analysis_object.to_dict()
    _write_json(output / "repository-analysis.json", analysis)

    inventory_object = build_capability_inventory(analysis_object)
    inventory = inventory_object.to_dict()
    _write_json(output / "capability-inventory.json", inventory)

    discovery = build_discovery_context(
        analysis=analysis,
        inventory=inventory,
        repository=repository_evidence,
    )
    _write_json(output / "discovery-context.json", discovery)

    proposal_provider = RecordingProvider(
        provider,
        records_dir / "proposals.json",
    )
    proposals = generate_feature_proposals(
        provider=proposal_provider,
        discovery_context=discovery,
        candidate_count=candidate_count,
        id_prefix="AUTO",
    )
    _write_json(output / "generated-proposals.json", proposals)

    evaluation = evaluate_feature_candidates(proposals, discovery)
    _write_json(output / "candidate-evaluation.json", evaluation)

    evaluation_records = evaluation.get("candidates")

    if not isinstance(evaluation_records, list):
        raise FactoryPipelineError("Structural evaluator returned invalid results.")

    evaluation_by_id = {}

    for record in evaluation_records:
        if not isinstance(record, Mapping):
            raise FactoryPipelineError("Structural evaluation contains an invalid record.")

        candidate_id = record.get("id")

        if candidate_id in evaluation_by_id:
            raise FactoryPipelineError(
                f"Structural evaluator duplicated candidate: {candidate_id}"
            )

        evaluation_by_id[candidate_id] = record

    if set(evaluation_by_id) != {item["id"] for item in proposals}:
        raise FactoryPipelineError(
            "Structural evaluator did not return one result per proposal."
        )

    structurally_valid = [
        candidate
        for candidate in proposals
        if evaluation_by_id[candidate["id"]].get("status")
        == "ready_for_absence_verification"
    ]

    # Runtime-check each structurally valid candidate before distinctness,
    # source inspection, or implementation generation.
    absence_reports: dict[str, dict[str, Any]] = {}
    absence_passed: list[Mapping[str, Any]] = []
    absence_errors: dict[str, str] = {}

    for candidate in structurally_valid:
        candidate_id = candidate["id"]
        stage_path = candidate_evidence / f"{candidate_id}-absence-verification.json"
        try:
            probes = candidate.get("absence_probes")
            if not isinstance(probes, list) or not probes:
                raise FactoryPipelineError(
                    "Candidate has no valid absence_probes list."
                )

            report = verify_candidate_absences(
                repository_root=verification.root,
                probes=probes,
                timeout_seconds=min(float(timeout_seconds), 30.0),
            )
            _write_json(stage_path, report)
            absence_reports[candidate_id] = report

            if not _absence_report_passes(report, probes):
                statuses = [
                    item.get("status", "missing_status")
                    for item in report.get("results", [])
                    if isinstance(item, Mapping)
                ]
                absence_errors[candidate_id] = (
                    "Runtime absence verification did not establish absence "
                    f"for every probe: {statuses}"
                )
            else:
                absence_passed.append(candidate)
        except Exception as exc:
            absence_errors[candidate_id] = (
                f"{type(exc).__name__}: {exc}"
            )
            _write_json(stage_path, {
                "status": "verification_error",
                "candidate_id": candidate_id,
                "error": absence_errors[candidate_id],
                "behavioural_novelty_claim": False,
            })

    if len(absence_passed) < 2:
        distinctness = {
            "method": "not_run_insufficient_absence_verified_candidates",
            "semantic_distinctness_proven": False,
            "human_review_required": True,
            "decisions": [],
        }
    else:
        reviewer = RecordingProvider(
            provider,
            records_dir / "distinctness.json",
        )
        distinctness = screen_candidate_distinctness(
            reviewer,
            absence_passed,
        )

    _write_json(output / "distinctness-review.json", distinctness)

    decisions = {
        item["candidate_id"]: item
        for item in distinctness["decisions"]
    }

    candidate_results: list[dict[str, Any]] = []
    qualified: list[dict[str, Any]] = []

    for candidate in proposals:
        candidate_id = candidate["id"]
        structural = evaluation_by_id[candidate_id]
        stage = "structural_evaluation"
        package_path = None

        try:
            if structural.get("status") != "ready_for_absence_verification":
                raise FactoryPipelineError(
                    "Candidate failed structural evaluation: "
                    + "; ".join(structural.get("issues", []))
                )

            stage = "runtime_absence_verification"
            if candidate_id in absence_errors:
                raise FactoryPipelineError(absence_errors[candidate_id])
            if candidate_id not in absence_reports or not _absence_report_passes(
                absence_reports[candidate_id], candidate.get("absence_probes", [])
            ):
                raise FactoryPipelineError(
                    "Candidate did not pass runtime absence verification."
                )

            stage = "distinctness_screen"
            decision = decisions.get(candidate_id)

            if not decision or decision.get("status") != "distinct":
                raise FactoryPipelineError(
                    "Candidate did not pass semantic-overlap screening."
                )

            stage = "source_context"
            source_context, source_paths = _build_source_context(
                verification.root,
                analysis,
                candidate,
            )

            implementation_candidate = dict(candidate)
            implementation_candidate["affected_modules"] = source_paths

            stage = "regression_selection"
            selection = select_regression_tests(
                repository_path=verification.root,
                candidate=candidate,
                analysis=analysis,
                inventory=inventory,
            )
            _write_json(
                candidate_evidence / f"{candidate_id}-regression.json",
                selection,
            )

            stage = "implementation_generation"
            implementation_provider = RecordingProvider(
                provider,
                records_dir / f"{candidate_id}-implementation.json",
            )
            implementation = generate_implementation(
                provider=implementation_provider,
                candidate=implementation_candidate,
                source_context=source_context,
            )

            stage = "local_nop_oracle"
            validation = validate_generated_implementation(
                repository_path=verification.root,
                base_commit=verification.base_commit,
                candidate_id=candidate_id,
                allowed_paths=source_paths,
                implementation=implementation,
                regression_node_ids=selection["node_ids"],
                output_dir=candidate_evidence / candidate_id / "local-validation",
                timeout_seconds=timeout_seconds,
            )
            validation_data = validation.to_dict()
            _write_json(
                candidate_evidence / f"{candidate_id}-local-validation.json",
                validation_data,
            )

            task_id = _slug(f"{candidate_id}-{candidate['title']}")

            artifacts = TaskArtifacts(
                task_id=task_id,
                title=candidate["title"],
                instruction=_build_instruction(candidate),
                repository_url=verification.origin_url,
                base_commit=verification.base_commit,
                reference_patch=implementation.reference_patch,
                feature_tests=validation.feature_tests,
                regression_tests=selection["regression_tests"],
                fail_to_pass=_package_node_ids(validation.feature_node_ids),
                pass_to_pass=_package_node_ids(selection["node_ids"]),
                support_files=selection["support_files"],
                authors=["SpecMill"],
                keywords=["python", "feature-development", "automated-task"],
            )
            artifacts.validate()

            stage = "package_generation"
            package_path = build_harbor_task(artifacts, tasks_dir / task_id)

            stage = "harbor_qualification"
            harbor_report = validate_harbor_task(
                task_dir=package_path,
                output_dir=harbor_dir / task_id,
                timeout_seconds=harbor_timeout_seconds,
            )
            _write_json(
                candidate_evidence / f"{candidate_id}-harbor.json",
                harbor_report,
            )

            if not harbor_report.get("qualified"):
                raise FactoryPipelineError("Harbor NOP/Oracle qualification failed.")

            result = {
                "candidate_id": candidate_id,
                "title": candidate["title"],
                "status": "QUALIFIED",
                "task_id": task_id,
                "task_package": str(package_path),
                "local_validation": validation_data,
                "harbor_report": harbor_report,
                "distinctness_review": decision,
                "absence_verification": absence_reports[candidate_id],
                "runtime_absence_probes_verified": True,
                "constructor_api_absence_verified": all(
                    item.get("probe_type", "constructor_keyword")
                    == "constructor_keyword"
                    for item in candidate.get("absence_probes", [])
                ),
                "absence_probe_types": sorted({
                    item.get("probe_type", "constructor_keyword")
                    for item in candidate.get("absence_probes", [])
                }),
                "behavioural_novelty_proven": False,
                "semantic_distinctness_proven": False,
            }

            candidate_results.append(result)
            qualified.append(result)

        except Exception as exc:
            candidate_results.append({
                "candidate_id": candidate_id,
                "title": candidate.get("title"),
                "status": "REJECTED",
                "failure_stage": stage,
                "task_package": str(package_path) if package_path else None,
                "error": f"{type(exc).__name__}: {exc}",
            })

        _record_candidate(output, candidate_results, qualified)

        if len(qualified) >= target_count:
            break

    target_met = len(qualified) >= target_count

    result = {
        "schema_version": "1.0",
        "pipeline": "specmill_end_to_end_task_factory",
        "status": "COMPLETED" if target_met else "INCOMPLETE_TARGET_NOT_MET",
        "repository": repository_evidence,
        "model_provider": getattr(provider, "provider_name", type(provider).__name__),
        "model": getattr(provider, "model_name", "unspecified"),
        "baseline_status": baseline.status,
        "target_task_count": target_count,
        "proposal_count_requested": candidate_count,
        "proposal_count_generated": len(proposals),
        "structurally_valid_count": len(structurally_valid),
        "absence_verified_count": len(absence_passed),
        "qualified_task_count": len(qualified),
        "target_met": target_met,
        "candidate_results": candidate_results,
        "qualified_tasks": qualified,
        "evidence_directories": {
            "generation_records": str(records_dir),
            "candidate_evidence": str(candidate_evidence),
            "harbor": str(harbor_dir),
            "packages": str(tasks_dir),
        },
        "limitations": [
            "Runtime absence verification checks only allowlisted constructor, callable/method signature, and format-template probes; it does not prove behavioural novelty.",
            "Model-assisted distinctness screening is not proof of semantic novelty.",
            "Human review of feature behaviour remains necessary.",
            "Static symbol references guide regression selection but do not prove coverage.",
            "Only tasks passing local validation and Harbor qualification count.",
            "The current Harbor preflight is configured for the approved Click repository.",
            "Source files above the generation-context limit are rejected.",
        ],
    }

    _write_json(output / "pipeline-summary.json", result)
    return result