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
    verify_constructor_keyword,
)

SUPPORTED_SCHEMA_VERSION = "1.0"
VALID_STATUSES = {"present", "absent", "inconclusive", "error"}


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


def _assert_json_value(value: Any, path: str = "definition") -> None:
    """Reject Python-only values and non-string object keys recursively."""
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} contains a non-finite number.")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _assert_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} contains a non-string object key.")
            _assert_json_value(item, f"{path}.{key}")
        return
    raise ValueError(f"{path} contains a non-JSON value: {type(value).__name__}.")


def _load_definition(definition: Mapping[str, Any] | str | bytes) -> dict[str, Any]:
    """Load a mapping or JSON text. Python source and file paths are not accepted."""
    if isinstance(definition, Mapping):
        data = dict(definition)
    elif isinstance(definition, bytes):
        try:
            data = json.loads(definition.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Probe definition is not valid UTF-8 JSON: {exc}") from exc
    elif isinstance(definition, str):
        try:
            data = json.loads(definition)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Probe definition must be JSON data: {exc}") from exc
    else:
        raise ValueError("Probe definition must be a mapping or JSON text.")

    if not isinstance(data, dict):
        raise ValueError("Probe definition JSON must contain an object.")
    _assert_json_value(data)
    return data


def _validate_definition(data: dict[str, Any]) -> None:
    required = {
        "schema_version", "probe_id", "probe_type", "target", "scope", "input"
    }
    missing = required - data.keys()
    extra = data.keys() - required
    if missing:
        raise ValueError(f"Missing required probe fields: {sorted(missing)}")
    if extra:
        raise ValueError(f"Unsupported top-level probe fields: {sorted(extra)}")

    if data["schema_version"] != SUPPORTED_SCHEMA_VERSION:
        raise ValueError("Unsupported schema_version; expected '1.0'.")
    for field in ("probe_id", "probe_type", "scope"):
        value = data[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string.")

    identifier_pattern = r"[A-Za-z0-9][A-Za-z0-9._-]*"

    for field in ("probe_id", "probe_type"):
        if not re.fullmatch(identifier_pattern, data[field]):
            raise ValueError(
                f"{field} must contain only letters, digits, dots, "
                "underscores, or hyphens, and must start with a letter "
                "or digit."
            )

    target = data["target"]
    if not isinstance(target, dict) or set(target) != {"module", "symbol"}:
        raise ValueError("target must contain exactly 'module' and 'symbol'.")
    for field in ("module", "symbol"):
        value = target[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"target.{field} must be a non-empty string.")
        if any(not part.isidentifier() for part in value.split(".")):
            raise ValueError(f"target.{field} must be a dotted Python identifier.")

    if not isinstance(data["input"], dict):
        raise ValueError("input must be a JSON object.")

    if data["probe_type"] == "constructor_keyword":
        if data["scope"] != "constructor_api":
            raise ValueError(
                "constructor_keyword probes must use scope 'constructor_api'."
            )
        probe_input = data["input"]
        if set(probe_input) != {"keyword", "kwargs"}:
            raise ValueError(
                "constructor_keyword input must contain exactly 'keyword' and 'kwargs'."
            )
        keyword = probe_input["keyword"]
        kwargs = probe_input["kwargs"]
        if not isinstance(keyword, str) or not keyword.isidentifier():
            raise ValueError("input.keyword must be a Python identifier.")
        if not isinstance(kwargs, dict) or keyword not in kwargs:
            raise ValueError("input.kwargs must be an object containing input.keyword.")


def _result(
    *,
    data: dict[str, Any] | None,
    commit: str | None,
    status: str,
    observed: str,
    limitations: list[str],
    target_symbol: str | None = None,
) -> dict[str, Any]:
    if status not in VALID_STATUSES:
        status = "error"
        observed = "Internal verifier attempted to produce an invalid status."
        limitations = [
            "The probe did not produce behavioural evidence.",
            "An error must never be interpreted as absence.",
        ]

    probe_id = data.get("probe_id") if data else None
    if target_symbol is None and data and isinstance(data.get("target"), dict):
        target = data["target"]
        target_symbol = f'{target.get("module", "")}.{target.get("symbol", "")}'.strip(".")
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


def _constructor_keyword_handler(
    repository_root: Path,
    data: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    """Adapt the legacy constructor verifier to the declarative result contract."""
    target = data["target"]
    probe_input = data["input"]
    legacy = verify_constructor_keyword(
        repository_root=repository_root,
        module_name=target["module"],
        symbol_name=target["symbol"],
        keyword=probe_input["keyword"],
        kwargs=probe_input["kwargs"],
        timeout_seconds=timeout_seconds,
    )

    legacy_status = legacy.get("status")
    if legacy_status == "absent_at_constructor_api":
        status = "absent"
        observed = (
            f"Constructor rejected keyword '{probe_input['keyword']}' "
            "as an unexpected keyword."
        )
    elif legacy_status == "keyword_accepted":
        status = "present"
        observed = f"Constructor accepted keyword '{probe_input['keyword']}'."
    elif legacy_status in {"inconclusive", "timeout"}:
        status = "inconclusive"
        observed = legacy.get("exception") or legacy_status
    else:
        status = "error"
        observed = legacy.get("exception") or legacy_status or "Unknown verifier error."

    limitations = [
        "Evidence is limited to the constructor API and arguments in this probe.",
        "This result does not establish overall behavioural novelty.",
    ]
    if legacy_status == "wrong_source":
        limitations.append("Resolved target source was outside the repository.")
    if legacy_status == "timeout":
        limitations.append("Probe execution exceeded the configured timeout.")
    if legacy.get("stderr"):
        limitations.append("The subprocess emitted standard-error output.")

    result = {
        "status": status,
        "observed_behaviour": observed,
        "limitations": limitations,
        "source": legacy.get("source"),
        "return_code": legacy.get("return_code"),
    }
    return result


# Explicit registry: adding a new probe type requires registering a reviewed handler.
ProbeHandler = Callable[[Path, dict[str, Any], float], dict[str, Any]]
PROBE_HANDLERS: dict[str, ProbeHandler] = {
    "constructor_keyword": _constructor_keyword_handler,
}


def verify_probe_definition(
    repository_root: str | Path,
    probe_definition: Mapping[str, Any] | str | bytes,
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Validate and execute one declarative behavioural probe.

    Unsupported probe types are inconclusive. Invalid definitions and execution
    failures are errors. Only a supported handler's explicit evidence can yield
    present or absent, and those outcomes apply only to the declared scope.
    """
    root = Path(repository_root).expanduser().resolve()
    commit = _repository_commit(root) if root.is_dir() else None
    data: dict[str, Any] | None = None

    try:
        if not root.is_dir():
            raise ValueError(f"Repository directory does not exist: {root}")
        if (
            not isinstance(timeout_seconds, (int, float))
            or isinstance(timeout_seconds, bool)
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be a positive finite number.")

        data = _load_definition(probe_definition)
        _validate_definition(data)

        handler = PROBE_HANDLERS.get(data["probe_type"])
        if handler is None:
            return _result(
                data=data,
                commit=commit,
                status="inconclusive",
                observed=f"No handler is registered for probe type '{data['probe_type']}'.",
                limitations=[
                    "Unsupported probe type was not executed.",
                    "No conclusion about presence or absence can be drawn.",
                ],
            )

        handler_result = handler(root, data, float(timeout_seconds))
        status = handler_result.get("status")
        if status not in VALID_STATUSES:
            raise ValueError("Probe handler returned an invalid status.")

        result = _result(
            data=data,
            commit=commit,
            status=status,
            observed=str(handler_result.get("observed_behaviour", "")),
            limitations=list(handler_result.get("limitations", [])),
        )
        for field in ("source", "return_code"):
            if field in handler_result:
                result[field] = handler_result[field]
        return result

    except (ValueError, AbsenceVerificationError, OSError, TypeError) as exc:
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
        # Fail closed: unexpected handler/runtime failures are errors, never absence.
        return _result(
            data=data,
            commit=commit,
            status="error",
            observed=f"Unexpected verifier failure: {type(exc).__name__}: {exc}",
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
    return verify_probe_definition(repository_root, probe_json, timeout_seconds)
