"""Runtime verification of proposed Python constructor extensions."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any


class AbsenceVerificationError(ValueError):
    """Raised when an absence verification request is invalid."""


_PROBE_SCRIPT = r'''
import importlib
import inspect
import json
import pathlib
import sys

module_name, symbol_name, keyword, kwargs_json, root_text = sys.argv[1:]
root = pathlib.Path(root_text).resolve()

try:
    module = importlib.import_module(module_name)
    target = getattr(module, symbol_name)

    source = pathlib.Path(inspect.getfile(target)).resolve()

    if not source.is_relative_to(root):
        print(json.dumps({
            "status": "wrong_source",
            "source": str(source),
        }))
        raise SystemExit(3)

    kwargs = json.loads(kwargs_json)

    try:
        target(**kwargs)
    except TypeError as exc:
        message = str(exc)
        expected = f"unexpected keyword argument '{keyword}'"

        if expected in message:
            print(json.dumps({
                "status": "absent_at_constructor_api",
                "source": str(source),
                "exception": message,
            }))
            raise SystemExit(0)

        print(json.dumps({
            "status": "inconclusive",
            "source": str(source),
            "exception": message,
        }))
        raise SystemExit(4)

    except Exception as exc:
        print(json.dumps({
            "status": "inconclusive",
            "source": str(source),
            "exception": f"{type(exc).__name__}: {exc}",
        }))
        raise SystemExit(4)

    print(json.dumps({
        "status": "keyword_accepted",
        "source": str(source),
    }))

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

    if not parts or any(not part.isidentifier() for part in parts):
        raise AbsenceVerificationError(
            f"{field} must be a valid dotted Python identifier."
        )


def verify_constructor_keyword(
    repository_root: str | Path,
    module_name: str,
    symbol_name: str,
    keyword: str,
    kwargs: Mapping[str, Any],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Check whether a constructor accepts a proposed keyword.

    The target is imported in a separate Python process. The imported
    implementation must originate inside repository_root.

    An absent result establishes only that the keyword is unavailable
    at the tested constructor API.
    """

    root = Path(repository_root).resolve()

    if not root.is_dir():
        raise AbsenceVerificationError(
            f"Repository directory does not exist: {root}"
        )

    _validate_identifier_path(module_name, "module_name")
    _validate_identifier_path(symbol_name, "symbol_name")

    if not isinstance(keyword, str) or not keyword.isidentifier():
        raise AbsenceVerificationError("keyword must be a Python identifier.")

    if not isinstance(kwargs, Mapping) or keyword not in kwargs:
        raise AbsenceVerificationError(
            "kwargs must be a mapping containing the proposed keyword."
        )

    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or timeout_seconds <= 0
    ):
        raise AbsenceVerificationError(
            "timeout_seconds must be a positive number."
        )

    try:
        kwargs_json = json.dumps(dict(kwargs))
    except (TypeError, ValueError) as exc:
        raise AbsenceVerificationError(
            "Probe arguments must be JSON-serializable."
        ) from exc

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
        module_name,
        symbol_name,
        keyword,
        kwargs_json,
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
            "status": "timeout",
            "module": module_name,
            "symbol": symbol_name,
            "keyword": keyword,
            "scope": "constructor_api_only",
        }
    except OSError as exc:
        raise AbsenceVerificationError(
            f"Could not start verification process: {exc}"
        ) from exc

    try:
        result = json.loads(completed.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return {
            "status": "error",
            "module": module_name,
            "symbol": symbol_name,
            "keyword": keyword,
            "return_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "scope": "constructor_api_only",
        }

    return {
        "module": module_name,
        "symbol": symbol_name,
        "keyword": keyword,
        **result,
        "return_code": completed.returncode,
        "stderr": completed.stderr.strip(),
        "scope": "constructor_api_only",
        "behavioural_novelty_proven": False,
    }


def verify_candidate_absences(
    repository_root: str | Path,
    probes: list[Mapping[str, Any]],
    timeout_seconds: float = 10,
) -> dict[str, Any]:
    """Run a collection of constructor-keyword absence probes."""

    if not isinstance(probes, list):
        raise AbsenceVerificationError("probes must be a list.")

    results = []

    for probe in probes:
        if not isinstance(probe, Mapping):
            raise AbsenceVerificationError(
                "Each probe must be a mapping."
            )

        required = {"id", "module", "symbol", "keyword", "kwargs"}
        missing = required.difference(probe)

        if missing:
            raise AbsenceVerificationError(
                f"Probe is missing fields: {sorted(missing)}"
            )

        result = verify_constructor_keyword(
            repository_root=repository_root,
            module_name=probe["module"],
            symbol_name=probe["symbol"],
            keyword=probe["keyword"],
            kwargs=probe["kwargs"],
            timeout_seconds=timeout_seconds,
        )

        result["candidate_id"] = probe["id"]
        results.append(result)

    absent = sum(
        item["status"] == "absent_at_constructor_api"
        for item in results
    )

    return {
        "schema_version": "1.0",
        "verification_method": "isolated_runtime_constructor_probe",
        "repository_root": str(Path(repository_root).resolve()),
        "summary": {
            "total_probes": len(results),
            "absent_at_constructor_api": absent,
            "keyword_accepted": sum(
                item["status"] == "keyword_accepted"
                for item in results
            ),
            "inconclusive": sum(
                item["status"] == "inconclusive"
                for item in results
            ),
            "other_results": len(results) - absent - sum(
                item["status"] in {
                    "keyword_accepted", "inconclusive"
                }
                for item in results
            ),
        },
        "behavioural_novelty_claim": False,
        "results": results,
    }
