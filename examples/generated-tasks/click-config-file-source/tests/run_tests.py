"""Run feature and regression tests and calculate the Harbor reward."""

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEST_ROOT = Path(__file__).resolve().parent
LOG_ROOT = Path("/logs/verifier")


def load_manifest(name):
    path = TEST_ROOT / name
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, list) or not data:
        raise ValueError(f"{name} must contain a non-empty JSON array.")

    for item in data:
        if not isinstance(item, str) or "::" not in item:
            raise ValueError(f"Invalid pytest node ID in {name}: {item!r}")

        relative_path = item.split("::", 1)[0]
        resolved = (TEST_ROOT / relative_path).resolve()

        if not resolved.is_relative_to(TEST_ROOT.resolve()):
            raise ValueError(f"Test path escapes tests directory: {item}")

        if not resolved.is_file():
            raise FileNotFoundError(f"Test file not found: {resolved}")

    return data


def run_suite(name, node_ids):
    report = LOG_ROOT / f"{name}.xml"
    log = LOG_ROOT / f"{name}.log"

    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--junitxml",
        str(report),
        *[
            str(TEST_ROOT / node.split("::", 1)[0]) + "::" + node.split("::", 1)[1]
            for node in node_ids
        ],
    ]

    print(f"\nRunning {name}: {len(node_ids)} tests", flush=True)

    result = subprocess.run(
        command,
        cwd=TEST_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    output = result.stdout + "\n" + result.stderr
    print(output, flush=True)
    log.write_text(output, encoding="utf-8")

    if not report.is_file():
        raise RuntimeError(f"Pytest did not produce {report}")

    root = ET.parse(report).getroot()
    cases = root.findall(".//testcase")

    total = len(cases)
    failed = sum(
        1 for case in cases
        if case.find("failure") is not None or case.find("error") is not None
    )
    skipped = sum(1 for case in cases if case.find("skipped") is not None)
    passed = total - failed - skipped

    return {
        "exit_code": result.returncode,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
    }


def main():
    LOG_ROOT.mkdir(parents=True, exist_ok=True)
    reward_path = LOG_ROOT / "reward.txt"

    try:
        regression_ids = load_manifest("pass_to_pass.json")
        feature_ids = load_manifest("fail_to_pass.json")

        regression = run_suite("regression", regression_ids)
        feature = run_suite("feature", feature_ids)

        regression_valid = (
            regression["exit_code"] == 0
            and regression["total"] > 0
            and regression["failed"] == 0
            and regression["skipped"] == 0
        )

        # Pytest exit code 1 is expected when feature assertions fail
        # during NOP validation. Codes 2-5 indicate other failures.
        feature_valid = (
            feature["exit_code"] in (0, 1)
            and feature["total"] > 0
        )

        if not regression_valid or not feature_valid:
            reward = 0.0
        else:
            reward = feature["passed"] / feature["total"]

        summary = {
            "regression": regression,
            "feature": feature,
            "reward": round(reward, 4),
        }

        (LOG_ROOT / "summary.json").write_text(
            json.dumps(summary, indent=2),
            encoding="utf-8",
        )
        reward_path.write_text(f"{reward:.4f}\n", encoding="utf-8")

        print("\nVALIDATION SUMMARY")
        print(json.dumps(summary, indent=2))

    except Exception as exc:
        reward_path.write_text("0.0\n", encoding="utf-8")
        print(f"VERIFIER ERROR: {type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
