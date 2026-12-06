"""Declarative behavioural probe verification.

Probe definitions are JSON data only; they are never evaluated as Python code.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from specmill.absence_verification import (
    AbsenceVerificationError,
    verify_absence_probe,
)

SUPPORTED_SCHEMA_VERSION = "1.0"

VALID_STATUSES = {
    "present",
    "absent",
    "inconclusive",
    "error",
}

PROBE_SCOPES = {
    "constructor_keyword": "constructor_api",
    "method_signature_parameter": "method_signature",
    "callable_signature_parameter": "callable_signature",
    "format_template_token": "allowlisted_formatter_token",
}

IDENTIFIER_PATTERN = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9_.-]*"
)


def _repository_commit(repository_root: Path) -> str | None:
    """Return the current HEAD SHA, or None when Git metadata is unavailable."""

    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repository_root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if completed.returncode != 0:
        return None

    commit = completed.stdout.strip()

    return commit if len(commit) == 40 else None


def _assert_json_value(
    value: Any,
    path: str = "definition",
) -> None:
    """Reject Python-only values and non-string object keys recursively."""

    if value is None or isinstance(value, (str, bool, int)):
        return

    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(
                f"{path} contains a non-finite number."
            )
        return

    if isinstance(value, list):
        for index, item in enumerate(value):
            _assert_json_value(
                item,
                f"{path}[{index}]",
            )
        return

    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(
                    f"{path} contains a non-string object key."
                )

            _assert_json_value(
                item,
                f"{path}.{key}",
            )
        return

    raise ValueError(
        f"{path} contains a non-JSON value: "
        f"{type(value).__name__}."
    )


def _load_definition(
    definition: Mapping[str, Any] | str | bytes,
) -> dict[str, Any]:
    """Load a mapping or JSON text."""

    if isinstance(definition, Mapping):
        data = dict(definition)

    elif isinstance(definition, bytes):
        try:
            data = json.loads(
                definition.decode("utf-8-sig")
            )
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
        ) as exc:
            raise ValueError(
                f"Probe definition is not valid UTF-8 JSON: {exc}"
            ) from exc

    elif isinstance(definition, str):
        try:
            data = json.loads(definition)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Probe definition must be JSON data: {exc}"
            ) from exc

    else:
        raise ValueError(
            "Probe definition must be a mapping or JSON text."
        )

    if not isinstance(data, dict):
        raise ValueError(
            "Probe definition JSON must contain an object."
        )

    _assert_json_value(data)

    return data


def _validate_definition(
    data: dict[str, Any],
) -> None:
    """Validate the declarative probe structure."""

    required = {
        "schema_version",
        "probe_id",
        "probe_type",
        "target",
        "scope",
        "input",
    }

    missing = required - data.keys()
    extra = data.keys() - required

    if missing:
        raise ValueError(
            f"Missing required probe fields: {sorted(missing)}"
        )

    if extra:
        raise ValueError(
            f"Unsupported top-level probe fields: {sorted(extra)}"
        )

    if data["schema_version"] != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(
            "Unsupported schema_version; expected '1.0'."
        )

    for field in ("probe_id", "probe_type", "scope"):
        value = data[field]

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{field} must be a non-empty string."
            )

        if field in {"probe_id", "probe_type"}:
            if not IDENTIFIER_PATTERN.fullmatch(value):
                raise ValueError(
                    f"{field} must be a valid identifier."
                )

    target = data["target"]

    if not isinstance(target, dict):
        raise ValueError(
            "target must be a JSON object."
        )

    if set(target) != {"module", "symbol"}:
        raise ValueError(
            "target must contain exactly 'module' and 'symbol'."
        )

    for field in ("module", "symbol"):
        value = target[field]

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"target.{field} must be a non-empty string."
            )

        if any(
            not part.isidentifier()
            for part in value.split(".")
        ):
            raise ValueError(
                f"target.{field} must be a dotted Python identifier."
            )

    probe_input = data["input"]

    if not isinstance(probe_input, dict):
        raise ValueError(
            "input must be a JSON object."
        )

    probe_type = data["probe_type"]

    # Unknown but syntactically valid probe types remain inconclusive.
    if probe_type not in PROBE_SCOPES:
        return

    expected_scope = PROBE_SCOPES[probe_type]

    if data["scope"] != expected_scope:
        raise ValueError(
            f"{probe_type} probes must use scope '{expected_scope}'."
        )

    if probe_type == "constructor_keyword":

        if set(probe_input) != {"keyword", "kwargs"}:
            raise ValueError(
                "constructor_keyword input must contain exactly "
                "'keyword' and 'kwargs'."
            )

        keyword = probe_input["keyword"]
        kwargs = probe_input["kwargs"]

        if (
            not isinstance(keyword, str)
            or not keyword.isidentifier()
        ):
            raise ValueError(
                "input.keyword must be a Python identifier."
            )

        if not isinstance(kwargs, dict):
            raise ValueError(
                "input.kwargs must be a JSON object."
            )

        if keyword not in kwargs:
            raise ValueError(
                "input.kwargs must be an object containing input.keyword."
            )

    elif probe_type == "method_signature_parameter":

        if set(probe_input) != {"method", "parameter"}:
            raise ValueError(
                "method_signature_parameter input must contain "
                "exactly 'method' and 'parameter'."
            )

        for field in ("method", "parameter"):
            value = probe_input[field]

            if (
                not isinstance(value, str)
                or not value.isidentifier()
            ):
                raise ValueError(
                    f"input.{field} must be a Python identifier."
                )

    elif probe_type == "callable_signature_parameter":

        if set(probe_input) != {"parameter"}:
            raise ValueError(
                "callable_signature_parameter input must contain "
                "exactly 'parameter'."
            )

        parameter = probe_input["parameter"]

        if (
            not isinstance(parameter, str)
            or not parameter.isidentifier()
        ):
            raise ValueError(
                "input.parameter must be a Python identifier."
            )

    elif probe_type == "format_template_token":

        expected_fields = {
            "probe_key",
            "method",
            "template",
        }

        if set(probe_input) != expected_fields:
            raise ValueError(
                "format_template_token input must contain exactly "
                "'probe_key', 'method', and 'template'."
            )

        for field in expected_fields:
            value = probe_input[field]

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"input.{field} must be a non-empty string."
                )

        if not probe_input["method"].isidentifier():
            raise ValueError(
                "input.method must be a Python identifier."
            )


def _result(
    *,
    data: dict[str, Any] | None,
    commit: str | None,
    status: str,
    observed: str,
    limitations: list[str],
    target_symbol: str | None = None,
) -> dict[str, Any]:
    """Build the stable declarative result structure."""

    if status not in VALID_STATUSES:
        status = "error"

        observed = (
            "Internal verifier attempted to produce an invalid status."
        )

        limitations = [
            "The probe did not produce behavioural evidence.",
            "An error must never be interpreted as absence.",
        ]

    probe_id = data.get("probe_id") if data else None

    if (
        target_symbol is None
        and data
        and isinstance(data.get("target"), dict)
    ):
        target = data["target"]

        target_symbol = (
            f'{target.get("module", "")}.'
            f'{target.get("symbol", "")}'
        ).strip(".")

    return {
        "schema_version": SUPPORTED_SCHEMA_VERSION,
        "probe_id": probe_id,
        "target_symbol": target_symbol,
        "repository_commit": commit,
        "tested_scope": data.get("scope") if data else None,
        "observed_behaviour": observed,
        "status": status,
        "limitations": limitations,
        "behavioural_novelty_proven": False,
    }


def _absence_probe_handler(
    repository_root: Path,
    data: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    """Adapt the existing isolated verifier to declarative results."""

    target = data["target"]
    probe_input = data["input"]
    probe_type = data["probe_type"]

    legacy_probe = {
        "probe_type": probe_type,
        "module": target["module"],
        "symbol": target["symbol"],
    }

    legacy_probe.update(probe_input)

    legacy = verify_absence_probe(
        repository_root=repository_root,
        probe=legacy_probe,
        timeout_seconds=timeout_seconds,
    )

    legacy_status = legacy.get("status")

    absent_statuses = {
        "absent_at_constructor_api",
        "absent_parameter",
        "absent_template_token",
    }

    present_statuses = {
        "keyword_accepted",
        "parameter_present",
        "template_token_present",
    }

    inconclusive_statuses = {
        "inconclusive",
        "inconclusive_variadic_kwargs",
        "timeout",
    }

    if legacy_status in absent_statuses:
        status = "absent"

        if probe_type == "constructor_keyword":
            observed = (
                f"Constructor rejected keyword "
                f"'{probe_input['keyword']}' "
                "as an unexpected keyword."
            )
        else:
            observed = (
                f"The requested behaviour was absent "
                f"within scope '{legacy.get('scope')}'."
            )

    elif legacy_status in present_statuses:
        status = "present"

        if probe_type == "constructor_keyword":
            observed = (
                f"Constructor accepted keyword "
                f"'{probe_input['keyword']}'."
            )
        else:
            observed = (
                f"The requested behaviour was present "
                f"within scope '{legacy.get('scope')}'."
            )

    elif legacy_status in inconclusive_statuses:
        status = "inconclusive"

        observed = (
            legacy.get("exception")
            or legacy.get("stderr")
            or f"Probe execution was inconclusive: {legacy_status}."
        )

    else:
        status = "error"

        observed = (
            legacy.get("exception")
            or legacy.get("stderr")
            or f"Probe execution failed: {legacy_status}."
        )

    limitations = [
        "Evidence is limited to the probe type and declared scope.",
        "This result does not establish overall behavioural novelty.",
        "An absent result does not prove absence outside the tested scope.",
    ]

    if legacy_status == "wrong_source":
        limitations.append(
            "Resolved target source was outside the repository."
        )

    if legacy_status == "timeout":
        limitations.append(
            "Probe execution exceeded the configured timeout."
        )

    if legacy.get("stderr"):
        limitations.append(
            "The subprocess emitted standard-error output."
        )

    return {
        "status": status,
        "observed_behaviour": str(observed),
        "limitations": limitations,
        "source": legacy.get("source"),
        "return_code": legacy.get("return_code"),
        "execution_status": legacy_status,
        "execution_scope": legacy.get("scope"),
        "execution_result": legacy,
    }


ProbeHandler = Callable[
    [Path, dict[str, Any], float],
    dict[str, Any],
]

PROBE_HANDLERS: dict[str, ProbeHandler] = {
    "constructor_keyword": _absence_probe_handler,
    "method_signature_parameter": _absence_probe_handler,
    "callable_signature_parameter": _absence_probe_handler,
    "format_template_token": _absence_probe_handler,
}


def verify_probe_definition(
    repository_root: str | Path,
    probe_definition: Mapping[str, Any] | str | bytes,
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Validate and execute one declarative behavioural probe."""

    root = Path(repository_root).expanduser().resolve()

    commit = (
        _repository_commit(root)
        if root.is_dir()
        else None
    )

    data: dict[str, Any] | None = None

    try:
        if not root.is_dir():
            raise ValueError(
                f"Repository directory does not exist: {root}"
            )

        if (
            not isinstance(timeout_seconds, (int, float))
            or isinstance(timeout_seconds, bool)
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError(
                "timeout_seconds must be a positive finite number."
            )

        data = _load_definition(probe_definition)

        _validate_definition(data)

        handler = PROBE_HANDLERS.get(data["probe_type"])

        if handler is None:
            return _result(
                data=data,
                commit=commit,
                status="inconclusive",
                observed=(
                    "No handler is registered for probe type "
                    f"'{data['probe_type']}'."
                ),
                limitations=[
                    "Unsupported probe type was not executed.",
                    "No conclusion about presence or absence can be drawn.",
                ],
            )

        handler_result = handler(
            root,
            data,
            float(timeout_seconds),
        )

        status = handler_result.get("status")

        if status not in VALID_STATUSES:
            raise ValueError(
                "Probe handler returned an invalid status."
            )

        result = _result(
            data=data,
            commit=commit,
            status=status,
            observed=str(
                handler_result.get("observed_behaviour", "")
            ),
            limitations=list(
                handler_result.get("limitations", [])
            ),
        )

        for field in (
            "source",
            "return_code",
            "execution_status",
            "execution_scope",
            "execution_result",
        ):
            if field in handler_result:
                result[field] = handler_result[field]

        return result

    except (
        ValueError,
        AbsenceVerificationError,
        OSError,
        TypeError,
    ) as exc:

        return _result(
            data=data,
            commit=commit,
            status="error",
            observed=f"{type(exc).__name__}: {exc}",
            limitations=[
                "The probe did not produce behavioural evidence.",
                "An error must never be interpreted as absence.",
            ],
        )

    except Exception as exc:

        return _result(
            data=data,
            commit=commit,
            status="error",
            observed=(
                f"Unexpected verifier failure: "
                f"{type(exc).__name__}: {exc}"
            ),
            limitations=[
                "The probe did not produce behavioural evidence.",
                "An error must never be interpreted as absence.",
            ],
        )


def verify_probe_json(
    repository_root: str | Path,
    probe_json: str | bytes,
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Convenience entry point that accepts JSON text only."""

    return verify_probe_definition(
        repository_root,
        probe_json,
        timeout_seconds,
    )
def verify_candidate_probe_definitions(
    repository_root: str | Path,
    probes: list[Mapping[str, Any]],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Verify factory candidate probes through the declarative API.

    Returns the legacy 1.1 report structure expected by factory_pipeline.
    """

    if not isinstance(probes, list) or not probes:
        raise ValueError("probes must be a non-empty list.")

    results = []

    for probe in probes:
        if not isinstance(probe, Mapping):
            raise ValueError("Each probe must be a mapping.")

        candidate_id = probe.get("id")
        if not isinstance(candidate_id, str) or not candidate_id:
            raise ValueError("Each probe requires a non-empty id.")

        probe_type = probe.get("probe_type", "constructor_keyword")

        scopes = {
            "constructor_keyword": "constructor_api",
            "method_signature_parameter": "method_signature",
            "callable_signature_parameter": "callable_signature",
            "format_template_token": "allowlisted_formatter_token",
        }

        if probe_type not in scopes:
            raise ValueError(f"Unsupported probe type: {probe_type}")

        input_fields = {
            "constructor_keyword": ("keyword", "kwargs"),
            "method_signature_parameter": ("method", "parameter"),
            "callable_signature_parameter": ("parameter",),
            "format_template_token": ("probe_key", "method", "template"),
        }

        definition = {
            "schema_version": SUPPORTED_SCHEMA_VERSION,
            "probe_id": candidate_id,
            "probe_type": probe_type,
            "target": {
                "module": probe.get("module"),
                "symbol": probe.get("symbol"),
            },
            "scope": scopes[probe_type],
            "input": {
                field: probe.get(field)
                for field in input_fields[probe_type]
            },
        }

        declarative_result = verify_probe_definition(
            repository_root,
            definition,
            timeout_seconds,
        )

        legacy = declarative_result.get("execution_result", {})

        # Preserve the executor's original status and scope.
        result = {
            "candidate_id": candidate_id,
            "probe_type": probe_type,
            "module": probe.get("module"),
            "symbol": probe.get("symbol"),
            "status": legacy.get("status", declarative_result["status"]),
            "scope": legacy.get("scope"),
            "return_code": legacy.get("return_code"),
            "behavioural_novelty_proven": False,
        }

        for field in (
            "keyword",
            "method",
            "parameter",
            "probe_key",
            "template",
            "source",
            "signature",
            "exception",
            "stderr",
        ):
            if field in legacy:
                result[field] = legacy[field]
            elif field in probe:
                result[field] = probe[field]

        results.append(result)

    countable_statuses = (
        "absent_at_constructor_api",
        "keyword_accepted",
        "absent_parameter",
        "parameter_present",
        "absent_template_token",
        "template_token_present",
        "inconclusive",
    )

    summary = {
        "total_probes": len(results),
    }

    for status in countable_statuses:
        summary[status] = sum(
            item["status"] == status for item in results
        )

    summary["other_results"] = sum(
        item["status"] not in countable_statuses
        and item["status"] != "inconclusive_variadic_kwargs"
        for item in results
    )

    summary["inconclusive"] += sum(
        item["status"] == "inconclusive_variadic_kwargs"
        for item in results
    )

    return {
        "schema_version": "1.1",
        "verification_method": "allowlisted_isolated_runtime_probes",
        "repository_root": str(Path(repository_root).resolve()),
        "summary": summary,
        "behavioural_novelty_claim": False,
        "results": results,
    }