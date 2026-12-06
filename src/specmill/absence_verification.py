"""Allowlisted isolated runtime probes for proposed Python API extensions."""

from __future__ import annotations

import io
import json
import keyword as py_keyword
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any


class AbsenceVerificationError(ValueError):
    """Raised when an absence verification request is invalid."""


# This is deliberately the only executable formatter probe. Model-generated
# values cannot choose arbitrary classes, templates, methods, or Python code.
_FORMAT_PROBE_ALLOWLIST = {
    "click_progress_bar_rate": {
        "module": "click._termui_impl",
        "symbol": "ProgressBar",
        "method": "format_progress_line",
        "template": "%(label)s %(rate)s",
        "missing_token": "rate",
    }
}

SUPPORTED_PROBE_TYPES = {
    "constructor_keyword",
    "method_signature_parameter",
    "callable_signature_parameter",
    "format_template_token",
}


_PROBE_SCRIPT = r'''
import importlib
import inspect
import io
import json
import pathlib
import sys
import sysconfig

payload = json.loads(sys.argv[1])
root = pathlib.Path(sys.argv[2]).resolve()
probe_type = payload["probe_type"]
module_name = payload["module"]
symbol_name = payload["symbol"]

try:
    module = importlib.import_module(module_name)
    target = getattr(module, symbol_name)

    def ensure_repository_source(value):
        try:
            source = pathlib.Path(
                inspect.getsourcefile(value) or inspect.getfile(value)
            ).resolve()
        except (TypeError, OSError):
            source = pathlib.Path(
                inspect.getfile(inspect.getmodule(value))
            ).resolve()

        # Normal probes must always resolve inside the supplied repository.
        if source.is_relative_to(root):
            return source

        # The only permitted external source is the exact, validated Click
        # formatter probe. Its module and symbol are checked against the
        # runtime allowlist before this subprocess is launched.
        if probe_type == "format_template_token":
            purelib = pathlib.Path(
                sysconfig.get_paths()["purelib"]
            ).resolve()

            if (
                source.name == "_termui_impl.py"
                and source.parent.name == "click"
                and source.is_relative_to(purelib)
            ):
                return source

        print(json.dumps({
            "status": "wrong_source",
            "source": str(source),
        }))
        raise SystemExit(3)

    source_target = target

    if probe_type == "method_signature_parameter":
        source_target = getattr(target, payload["method"])
    elif probe_type not in {
        "constructor_keyword",
        "callable_signature_parameter",
        "format_template_token",
    }:
        print(json.dumps({
            "status": "error",
            "exception": "Unsupported probe type.",
        }))
        raise SystemExit(5)

    source = ensure_repository_source(source_target)

    if probe_type == "constructor_keyword":
        kwargs = payload["kwargs"]
        keyword = payload["keyword"]

        try:
            target(**kwargs)

        except TypeError as exc:
            message = str(exc)
            expected = f"unexpected keyword argument '{keyword}'"

            if expected in message:
                print(json.dumps({
                    "status": "absent_at_constructor_api",
                    "scope": "constructor_api_only",
                    "source": str(source),
                    "exception": message,
                }))
                raise SystemExit(0)

            print(json.dumps({
                "status": "inconclusive",
                "scope": "constructor_api_only",
                "source": str(source),
                "exception": message,
            }))
            raise SystemExit(4)

        except Exception as exc:
            print(json.dumps({
                "status": "inconclusive",
                "scope": "constructor_api_only",
                "source": str(source),
                "exception": f"{type(exc).__name__}: {exc}",
            }))
            raise SystemExit(4)

        print(json.dumps({
            "status": "keyword_accepted",
            "scope": "constructor_api_only",
            "source": str(source),
        }))
        raise SystemExit(0)

    if probe_type in {
        "method_signature_parameter",
        "callable_signature_parameter",
    }:
        parameter = payload["parameter"]
        signature = inspect.signature(source_target)

        if parameter in signature.parameters:
            status = "parameter_present"

        elif any(
            item.kind == inspect.Parameter.VAR_KEYWORD
            for item in signature.parameters.values()
        ):
            status = "inconclusive_variadic_kwargs"

        else:
            status = "absent_parameter"

        print(json.dumps({
            "status": status,
            "scope": (
                "method_signature_only"
                if probe_type == "method_signature_parameter"
                else "callable_signature_only"
            ),
            "source": str(source),
            "signature": str(signature),
            "parameter": parameter,
        }))

        raise SystemExit(
            0
            if status in {
                "parameter_present",
                "absent_parameter",
            }
            else 4
        )

    if probe_type == "format_template_token":
        # The only allowed handler constructs the Click ProgressBar with a
        # fixed template and invokes its known formatting method.
        definition = payload["format_probe"]

        bar = target(
            iterable=[],
            length=1,
            bar_template=definition["template"],
            file=io.StringIO(),
            show_eta=False,
        )

        try:
            rendered = getattr(bar, definition["method"])()

        except KeyError as exc:
            if exc.args and exc.args[0] == definition["missing_token"]:
                print(json.dumps({
                    "status": "absent_template_token",
                    "scope": "allowlisted_formatter_token",
                    "source": str(source),
                    "missing_token": definition["missing_token"],
                    "exception": str(exc),
                }))
                raise SystemExit(0)

            print(json.dumps({
                "status": "inconclusive",
                "scope": "allowlisted_formatter_token",
                "source": str(source),
                "exception": f"unexpected missing token: {exc}",
            }))
            raise SystemExit(4)

        except Exception as exc:
            print(json.dumps({
                "status": "inconclusive",
                "scope": "allowlisted_formatter_token",
                "source": str(source),
                "exception": f"{type(exc).__name__}: {exc}",
            }))
            raise SystemExit(4)

        print(json.dumps({
            "status": "template_token_present",
            "scope": "allowlisted_formatter_token",
            "source": str(source),
            "missing_token": definition["missing_token"],
            "rendered": rendered,
        }))
        raise SystemExit(0)

except SystemExit:
    raise

except Exception as exc:
    print(json.dumps({
        "status": "error",
        "exception": f"{type(exc).__name__}: {exc}",
    }))
    raise SystemExit(5)
'''


def _validate_identifier_path(value: str, field: str) -> None:
    parts = value.split(".")

    if not parts or any(
        not part.isidentifier() or py_keyword.iskeyword(part)
        for part in parts
    ):
        raise AbsenceVerificationError(
            f"{field} must be a valid dotted Python identifier."
        )


def _probe_type(probe: Mapping[str, Any]) -> str:
    value = probe.get("probe_type", "constructor_keyword")

    if not isinstance(value, str) or value not in SUPPORTED_PROBE_TYPES:
        raise AbsenceVerificationError(
            f"Unsupported probe_type: {value!r}"
        )

    return value


def _validate_probe_payload(
    probe: Mapping[str, Any],
) -> dict[str, Any]:
    probe_type = _probe_type(probe)
    module = probe.get("module")
    symbol = probe.get("symbol")

    if not isinstance(module, str) or not isinstance(symbol, str):
        raise AbsenceVerificationError(
            "Every probe requires module and symbol strings."
        )

    _validate_identifier_path(module, "module")
    _validate_identifier_path(symbol, "symbol")

    normalized: dict[str, Any] = {
        "probe_type": probe_type,
        "module": module,
        "symbol": symbol,
    }

    if probe_type == "constructor_keyword":
        keyword = probe.get("keyword")
        kwargs = probe.get("kwargs")

        if (
            not isinstance(keyword, str)
            or not keyword.isidentifier()
            or py_keyword.iskeyword(keyword)
        ):
            raise AbsenceVerificationError(
                "keyword must be a Python identifier."
            )

        if not isinstance(kwargs, Mapping) or keyword not in kwargs:
            raise AbsenceVerificationError(
                "kwargs must be a mapping containing the proposed keyword."
            )

        try:
            normalized["kwargs"] = json.loads(
                json.dumps(dict(kwargs))
            )
        except (TypeError, ValueError) as exc:
            raise AbsenceVerificationError(
                "Probe arguments must be JSON-serializable."
            ) from exc

        normalized["keyword"] = keyword

    elif probe_type == "method_signature_parameter":
        method = probe.get("method")
        parameter = probe.get("parameter")

        if (
            not isinstance(method, str)
            or not method.isidentifier()
            or py_keyword.iskeyword(method)
        ):
            raise AbsenceVerificationError(
                "method must be a Python identifier."
            )

        if (
            not isinstance(parameter, str)
            or not parameter.isidentifier()
            or py_keyword.iskeyword(parameter)
        ):
            raise AbsenceVerificationError(
                "parameter must be a Python identifier."
            )

        normalized["method"] = method
        normalized["parameter"] = parameter

    elif probe_type == "callable_signature_parameter":
        parameter = probe.get("parameter")

        if (
            not isinstance(parameter, str)
            or not parameter.isidentifier()
            or py_keyword.iskeyword(parameter)
        ):
            raise AbsenceVerificationError(
                "parameter must be a Python identifier."
            )

        normalized["parameter"] = parameter

    elif probe_type == "format_template_token":
        probe_key = probe.get("probe_key")

        if not isinstance(probe_key, str):
            raise AbsenceVerificationError(
                "format probe_key must be a string."
            )

        definition = _FORMAT_PROBE_ALLOWLIST.get(probe_key)

        if definition is None:
            raise AbsenceVerificationError(
                "format probe_key is not in the runtime allowlist."
            )

        if (
            module != definition["module"]
            or symbol != definition["symbol"]
            or probe.get("method") != definition["method"]
            or probe.get("template") != definition["template"]
        ):
            raise AbsenceVerificationError(
                "Format probe target does not match its allowlisted definition."
            )

        normalized.update({
            "probe_key": probe_key,
            "method": definition["method"],
            "template": definition["template"],
            "format_probe": dict(definition),
        })

    return normalized


def verify_absence_probe(
    repository_root: str | Path,
    probe: Mapping[str, Any],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Run one validated allowlisted probe in a separate Python process."""

    root = Path(repository_root).resolve()

    if not root.is_dir():
        raise AbsenceVerificationError(
            f"Repository directory does not exist: {root}"
        )

    if not isinstance(probe, Mapping):
        raise AbsenceVerificationError(
            "probe must be a mapping."
        )

    normalized = _validate_probe_payload(probe)

    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or timeout_seconds <= 0
    ):
        raise AbsenceVerificationError(
            "timeout_seconds must be a positive number."
        )

    env = os.environ.copy()
    source_paths = [
        str(root / "src"),
        str(root),
    ]

    existing_pythonpath = env.get("PYTHONPATH")

    if existing_pythonpath:
        source_paths.append(existing_pythonpath)

    env["PYTHONPATH"] = os.pathsep.join(source_paths)

    command = [
        sys.executable,
        "-c",
        _PROBE_SCRIPT,
        json.dumps(normalized),
        str(root),
    ]

    try:
        completed = subprocess.run(
            command,
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )

    except subprocess.TimeoutExpired:
        return {
            **{
                key: value
                for key, value in normalized.items()
                if key not in {"kwargs", "format_probe"}
            },
            "status": "timeout",
            "return_code": None,
            "scope": _scope_for(normalized["probe_type"]),
            "behavioural_novelty_proven": False,
        }

    except OSError as exc:
        raise AbsenceVerificationError(
            f"Could not start verification process: {exc}"
        ) from exc

    try:
        result = json.loads(
            completed.stdout.strip().splitlines()[-1]
        )

    except (json.JSONDecodeError, IndexError):
        return {
            **{
                key: value
                for key, value in normalized.items()
                if key not in {"kwargs", "format_probe"}
            },
            "status": "error",
            "return_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "scope": _scope_for(normalized["probe_type"]),
            "behavioural_novelty_proven": False,
        }

    return {
        **{
            key: value
            for key, value in normalized.items()
            if key not in {"kwargs", "format_probe"}
        },
        **result,
        "return_code": completed.returncode,
        "stderr": completed.stderr.strip(),
        "behavioural_novelty_proven": False,
    }


def _scope_for(probe_type: str) -> str:
    return {
        "constructor_keyword": "constructor_api_only",
        "method_signature_parameter": "method_signature_only",
        "callable_signature_parameter": "callable_signature_only",
        "format_template_token": "allowlisted_formatter_token",
    }[probe_type]


def verify_constructor_keyword(
    repository_root: str | Path,
    module_name: str,
    symbol_name: str,
    keyword: str,
    kwargs: Mapping[str, Any],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Backward-compatible constructor-keyword probe entry point."""

    result = verify_absence_probe(
        repository_root,
        {
            "probe_type": "constructor_keyword",
            "module": module_name,
            "symbol": symbol_name,
            "keyword": keyword,
            "kwargs": kwargs,
        },
        timeout_seconds,
    )

    return {
        **result,
        "module": module_name,
        "symbol": symbol_name,
        "keyword": keyword,
    }


def verify_candidate_absences(
    repository_root: str | Path,
    probes: list[Mapping[str, Any]],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Run a batch of allowlisted runtime API probes."""

    if not isinstance(probes, list) or not probes:
        raise AbsenceVerificationError(
            "probes must be a non-empty list."
        )

    results = []

    for probe in probes:
        if not isinstance(probe, Mapping):
            raise AbsenceVerificationError(
                "Each probe must be a mapping."
            )

        if not isinstance(probe.get("id"), str) or not probe["id"]:
            raise AbsenceVerificationError(
                "Each probe requires a non-empty id."
            )

        result = verify_absence_probe(
            repository_root=repository_root,
            probe=probe,
            timeout_seconds=timeout_seconds,
        )

        result["candidate_id"] = probe["id"]
        results.append(result)

    status_counts = {
        "absent_at_constructor_api": 0,
        "keyword_accepted": 0,
        "absent_parameter": 0,
        "parameter_present": 0,
        "absent_template_token": 0,
        "template_token_present": 0,
        "inconclusive": 0,
        "other_results": 0,
    }

    for item in results:
        status = item["status"]

        bucket = (
            status
            if status in status_counts and status != "other_results"
            else (
                "inconclusive"
                if status == "inconclusive_variadic_kwargs"
                else "other_results"
            )
        )

        status_counts[bucket] += 1

    return {
        "schema_version": "1.1",
        "verification_method": "allowlisted_isolated_runtime_probes",
        "repository_root": str(Path(repository_root).resolve()),
        "summary": {
            "total_probes": len(results),
            **status_counts,
        },
        "behavioural_novelty_claim": False,
        "results": results,
    }