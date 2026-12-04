"""Orchestration pipeline for SpecMill candidate qualification."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from specmill.repository import verify_repository
from specmill.baseline import run_baseline
from specmill.adapters.python import PythonRepositoryAdapter
from specmill.capabilities import build_capability_inventory
from specmill.feature_discovery import (
    build_discovery_context,
    evaluate_feature_candidates,
)
from specmill.absence_verification import verify_candidate_absences


class PipelineError(Exception):
    """Raised when candidate pipeline execution fails."""


READY_STATUS = "ready_for_absence_verification"


def _read_json_list(path: Path, label: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineError(f"Cannot read {label}: {exc}") from exc

    if not isinstance(data, list) or not all(
        isinstance(item, dict) for item in data
    ):
        raise PipelineError(f"{label} must contain a JSON list of objects.")

    return data


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _validated_ids(records: list[dict], label: str) -> list[str]:
    ids = []

    for record in records:
        value = record.get("id")
        if not isinstance(value, str) or not value.strip():
            raise PipelineError(f"Every {label} entry must have a non-empty ID.")
        ids.append(value)

    if len(ids) != len(set(ids)):
        raise PipelineError(f"{label} IDs must be unique.")

    return ids


def run_candidate_pipeline(
    repository_path: str | Path,
    base_commit: str,
    expected_remote: str,
    output_dir: str | Path,
    candidate_file: str | Path,
    probe_file: str | Path,
    timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Run repository analysis and gated candidate qualification."""

    try:
        verification = verify_repository(
            repository_path=repository_path,
            base_commit=base_commit,
            expected_remote=expected_remote,
        )
    except Exception as exc:
        raise PipelineError(f"Repository verification failed: {exc}") from exc

    output = Path(output_dir).expanduser().resolve()

    try:
        output.relative_to(verification.root)
    except ValueError:
        pass
    else:
        raise PipelineError("Pipeline evidence must be outside the repository.")

    candidates = _read_json_list(
        Path(candidate_file), "candidate specifications"
    )
    probes = _read_json_list(Path(probe_file), "constructor probes")

    candidate_ids = _validated_ids(candidates, "candidate")
    probe_ids = _validated_ids(probes, "probe")

    if not candidate_ids:
        raise PipelineError("At least one candidate is required.")

    unknown_probe_ids = set(probe_ids) - set(candidate_ids)
    if unknown_probe_ids:
        raise PipelineError(
            f"Probes reference unknown candidates: {sorted(unknown_probe_ids)}"
        )

    output.mkdir(parents=True, exist_ok=True)

    repository_evidence = {
        "name": verification.root.name,
        "root": str(verification.root),
        "remote": verification.origin_url,
        "base_commit": verification.base_commit,
        "head_commit": verification.head_commit,
        "working_tree_clean": verification.working_tree_clean,
    }

    _write_json(
        output / "repository-verification.json",
        repository_evidence,
    )

    baseline = run_baseline(
        repository_path=verification.root,
        base_commit=base_commit,
        output_dir=output / "baseline",
        expected_remote=expected_remote,
        timeout_seconds=timeout_seconds,
    )

    baseline_data = asdict(baseline)
    _write_json(output / "baseline-report.json", baseline_data)

    if baseline.status != "PASS" or not baseline.repository_clean_after:
        raise PipelineError(
            f"Baseline did not pass: status={baseline.status}. "
            "Candidate evaluation stopped."
        )

    analysis = PythonRepositoryAdapter().analyze(verification.root)
    analysis_data = analysis.to_dict()
    _write_json(output / "repository-analysis.json", analysis_data)

    inventory = build_capability_inventory(analysis)
    inventory_data = inventory.to_dict()
    _write_json(output / "capability-inventory.json", inventory_data)

    discovery_context = build_discovery_context(
        analysis=analysis_data,
        inventory=inventory_data,
        repository=repository_evidence,
    )
    _write_json(output / "discovery-context.json", discovery_context)

    evaluation = evaluate_feature_candidates(
        candidates=candidates,
        discovery_context=discovery_context,
    )

    _write_json(output / "candidate-evaluation.json", evaluation)

    evaluated = evaluation.get("candidates")
    if not isinstance(evaluated, list):
        raise PipelineError("Structural evaluator returned an invalid result.")

    evaluation_by_id = {}

    for item in evaluated:
        candidate_id = item.get("id")
        if candidate_id not in candidate_ids:
            raise PipelineError(
                f"Structural evaluator returned an unknown candidate: {candidate_id}"
            )
        if candidate_id in evaluation_by_id:
            raise PipelineError(
                f"Structural evaluator duplicated candidate: {candidate_id}"
            )
        evaluation_by_id[candidate_id] = item

    if set(evaluation_by_id) != set(candidate_ids):
        raise PipelineError(
            "Structural evaluator did not return a result for every candidate."
        )

    eligible_ids = [
        candidate_id
        for candidate_id in candidate_ids
        if evaluation_by_id[candidate_id].get("status") == READY_STATUS
    ]

    rejected_ids = [
        candidate_id
        for candidate_id in candidate_ids
        if candidate_id not in eligible_ids
    ]

    # GATE 1: structurally rejected candidates cannot reach absence verification.
    if not eligible_ids:
        absence = {
            "schema_version": "1.0",
            "verification_method": "skipped_structural_gate",
            "status": "SKIPPED",
            "summary": {
                "total_probes": 0,
                "absent_at_constructor_api": 0,
                "keyword_accepted": 0,
                "inconclusive": 0,
                "other_results": 0,
            },
            "results": [],
        }

        _write_json(output / "absence-verification.json", absence)

    else:
        probe_by_id = {
            probe["id"]: probe
            for probe in probes
        }

        missing_probe_ids = [
            candidate_id
            for candidate_id in eligible_ids
            if candidate_id not in probe_by_id
        ]

        if missing_probe_ids:
            raise PipelineError(
                "Structurally eligible candidates have no absence probes: "
                f"{missing_probe_ids}"
            )

        eligible_probes = [
            probe_by_id[candidate_id]
            for candidate_id in eligible_ids
        ]

        absence = verify_candidate_absences(
            repository_root=verification.root,
            probes=eligible_probes,
        )

        _write_json(output / "absence-verification.json", absence)

    absence_results = absence.get("results", [])
    if not isinstance(absence_results, list):
        raise PipelineError("Absence verifier returned invalid results.")

    absence_by_id = {}

    for item in absence_results:
        candidate_id = item.get("candidate_id")

        if candidate_id not in eligible_ids:
            raise PipelineError(
                f"Absence verifier returned an unexpected candidate: {candidate_id}"
            )

        if candidate_id in absence_by_id:
            raise PipelineError(
                f"Absence verifier duplicated candidate: {candidate_id}"
            )

        absence_by_id[candidate_id] = item

    if eligible_ids and set(absence_by_id) != set(eligible_ids):
        raise PipelineError(
            "Absence verifier did not return results for every eligible candidate."
        )

    candidate_results = []

    for candidate_id in candidate_ids:
        structural = evaluation_by_id[candidate_id]
        api_check = absence_by_id.get(candidate_id)

        structurally_ready = candidate_id in eligible_ids
        constructor_absent = (
            api_check is not None
            and api_check.get("status") == "absent_at_constructor_api"
        )

        candidate_results.append({
            "candidate_id": candidate_id,
            "structural_status": structural.get("status"),
            "structural_issues": structural.get("issues", []),
            "absence_status": (
                api_check.get("status")
                if api_check is not None
                else "not_run_structural_rejection"
            ),
            "constructor_api_absent": constructor_absent,
            "ready_for_behavioural_validation": constructor_absent,
            "behavioural_novelty_proven": False,
            "semantic_distinctness_proven": False,
            "task_package_generated": False,
        })

    absence_count = len(absence_by_id)
    absent_count = sum(
        item["constructor_api_absent"] for item in candidate_results
    )

    if not eligible_ids:
        pipeline_status = "BLOCKED_NO_STRUCTURALLY_VALID_CANDIDATES"
    elif rejected_ids or absent_count != len(eligible_ids):
        pipeline_status = "COMPLETED_WITH_BLOCKED_CANDIDATES"
    else:
        pipeline_status = "COMPLETED"

    result = {
        "schema_version": "1.0",
        "pipeline": "candidate_discovery_and_qualification",
        "status": pipeline_status,
        "repository": repository_evidence,
        "baseline": baseline_data,
        "candidate_summary": {
            "total": len(candidate_results),
            "structurally_eligible": len(eligible_ids),
            "structurally_rejected": len(rejected_ids),
            "absence_checks_run": absence_count,
            "constructor_api_absent": absent_count,
            "ready_for_behavioural_validation": absent_count,
            "behaviourally_validated": 0,
            "semantically_distinct": 0,
            "task_packages_generated": 0,
        },
        "stage_gates": {
            "structural_evaluation": {
                "passed": eligible_ids,
                "rejected": rejected_ids,
            },
            "absence_verification": {
                "executed": bool(eligible_ids),
                "checked": eligible_ids,
                "skipped": rejected_ids,
            },
        },
        "candidates": candidate_results,
        "limitations": [
            "Constructor-level absence does not prove behavioural novelty.",
            "Structural evaluation does not prove semantic distinctness.",
            "This pipeline does not generate implementations or Harbor packages.",
        ],
    }

    _write_json(output / "pipeline-summary.json", result)

    return result

def run_proposal_pipeline(
    repository_path: str | Path,
    base_commit: str,
    expected_remote: str,
    output_dir: str | Path,
    provider: Any,
    candidate_count: int = 10,
    timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Generate feature proposals from repository evidence and evaluate them.

    This stage does not claim behavioural novelty, generate implementations,
    or create Harbor task packages.
    """
    from specmill.proposal_generation import generate_feature_proposals

    try:
        verification = verify_repository(
            repository_path=repository_path,
            base_commit=base_commit,
            expected_remote=expected_remote,
        )
    except Exception as exc:
        raise PipelineError(
            f"Repository verification failed: {exc}"
        ) from exc

    output = Path(output_dir).expanduser().resolve()

    try:
        output.relative_to(verification.root)
    except ValueError:
        pass
    else:
        raise PipelineError(
            "Pipeline evidence must be outside the target repository."
        )

    output.mkdir(parents=True, exist_ok=True)

    repository_evidence = {
        "name": verification.root.name,
        "root": str(verification.root),
        "remote": verification.origin_url,
        "base_commit": verification.base_commit,
        "head_commit": verification.head_commit,
        "working_tree_clean": verification.working_tree_clean,
    }

    _write_json(
        output / "repository-verification.json",
        repository_evidence,
    )

    baseline = run_baseline(
        repository_path=verification.root,
        base_commit=base_commit,
        output_dir=output / "baseline",
        expected_remote=expected_remote,
        timeout_seconds=timeout_seconds,
    )

    baseline_data = asdict(baseline)
    _write_json(output / "baseline-report.json", baseline_data)

    if baseline.status != "PASS" or not baseline.repository_clean_after:
        raise PipelineError(
            f"Baseline did not pass: status={baseline.status}. "
            "Proposal generation stopped."
        )

    analysis = PythonRepositoryAdapter().analyze(verification.root)
    analysis_data = analysis.to_dict()
    _write_json(output / "repository-analysis.json", analysis_data)

    inventory = build_capability_inventory(analysis)
    inventory_data = inventory.to_dict()
    _write_json(output / "capability-inventory.json", inventory_data)

    discovery_context = build_discovery_context(
        analysis=analysis_data,
        inventory=inventory_data,
        repository=repository_evidence,
    )
    _write_json(output / "discovery-context.json", discovery_context)

    proposals = generate_feature_proposals(
        provider=provider,
        discovery_context=discovery_context,
        candidate_count=candidate_count,
        id_prefix="AUTO",
    )
    _write_json(output / "generated-proposals.json", proposals)

    evaluation = evaluate_feature_candidates(
        candidates=proposals,
        discovery_context=discovery_context,
    )
    _write_json(output / "candidate-evaluation.json", evaluation)

    evaluated = evaluation.get("candidates")

    if not isinstance(evaluated, list):
        raise PipelineError(
            "Structural evaluator returned an invalid result."
        )

    proposal_ids = [item["id"] for item in proposals]
    evaluation_by_id = {}

    for item in evaluated:
        candidate_id = item.get("id")

        if candidate_id not in proposal_ids:
            raise PipelineError(
                f"Evaluator returned unknown candidate: {candidate_id}"
            )

        if candidate_id in evaluation_by_id:
            raise PipelineError(
                f"Evaluator duplicated candidate: {candidate_id}"
            )

        evaluation_by_id[candidate_id] = item

    if set(evaluation_by_id) != set(proposal_ids):
        raise PipelineError(
            "Evaluator did not return results for every generated proposal."
        )

    candidate_results = []

    for proposal_id in proposal_ids:
        item = evaluation_by_id[proposal_id]

        candidate_results.append({
            "candidate_id": proposal_id,
            "title": item.get("title"),
            "structural_status": item.get("status"),
            "issues": item.get("issues", []),
            "behavioural_novelty_proven": False,
            "semantic_distinctness_proven": False,
            "reference_implementation_generated": False,
            "task_package_generated": False,
        })

    eligible = sum(
        item["structural_status"] == READY_STATUS
        for item in candidate_results
    )

    rejected = len(candidate_results) - eligible

    if eligible == 0:
        status = "BLOCKED_NO_QUALIFIED_PROPOSALS"
    elif rejected:
        status = "COMPLETED_WITH_REJECTED_PROPOSALS"
    else:
        status = "PROPOSALS_STRUCTURALLY_QUALIFIED"

    result = {
        "schema_version": "1.0",
        "pipeline": "autonomous_feature_proposal_generation",
        "status": status,
        "repository": repository_evidence,
        "model_provider": type(provider).__name__,
        "baseline_status": baseline.status,
        "candidate_summary": {
            "generated": len(proposals),
            "structurally_qualified": eligible,
            "rejected": rejected,
            "behaviourally_validated": 0,
            "semantically_distinct": 0,
            "reference_implementations_generated": 0,
            "task_packages_generated": 0,
        },
        "candidates": candidate_results,
        "limitations": [
            "Structural acceptance does not establish behavioural novelty.",
            "Structural acceptance does not establish semantic distinctness.",
            "A mock provider is not evidence of live model generation.",
            "Reference implementations and tests are not generated by this stage.",
            "Harbor task packages are not generated by this stage.",
        ],
    }

    _write_json(output / "pipeline-summary.json", result)
    return result
