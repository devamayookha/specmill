"""Command-line interface for SpecMill."""

import argparse
import json
import sys
from pathlib import Path

from specmill.adapters.python import (
    PythonRepositoryAdapter,
    RepositoryAnalysisError,
)
from specmill.capabilities import (
    CapabilityAnalysisError,
    build_capability_inventory,
)
from specmill.baseline import (
    BaselineExecutionError,
    run_baseline,
)
from specmill.repository import (
    RepositoryVerificationError,
    verify_repository,
)

from specmill.harbor_validation import (
    HarborValidationError,
    validate_harbor_task,
)


from specmill.factory_pipeline import run_factory_pipeline
from specmill.providers import OpenAICompatibleProvider


DEFAULT_REMOTE = "https://github.com/pallets/click.git"


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""

    parser = argparse.ArgumentParser(
        prog="specmill",
        description="A reusable automated software-development task factory.",
    )

    parser.add_argument(
        "--version",
        action="version",
        version="SpecMill 0.1.0",
    )

    subparsers = parser.add_subparsers(dest="command")

    verify_parser = subparsers.add_parser(
        "verify",
        help="Verify a repository's identity and integrity.",
    )

    baseline_parser = subparsers.add_parser(
        "baseline",
        help="Run the repository's existing test suite.",
    )

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Statically analyse a Python repository.",
    )

    capabilities_parser = subparsers.add_parser(
        "capabilities",
        help="Build a capability inventory and static test-evidence map.",
    )

    harbor_parser = subparsers.add_parser(
        "harbor-validate",
        help="Run Harbor NOP and Oracle validation for a task package.",
    )
    harbor_parser.add_argument(
        "--task",
        required=True,
        type=Path,
        help="Path to the generated Harbor task package.",
    )
    harbor_parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="New or empty evidence directory outside the task package.",
    )
    harbor_parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=1800,
        help="Maximum runtime for each Harbor agent run.",
    )

    factory_parser = subparsers.add_parser(
        "factory",
        help="Generate and qualify feature-development tasks.",
    )
    factory_parser.add_argument("--repo", required=True, type=Path)
    factory_parser.add_argument("--base-commit", required=True)
    factory_parser.add_argument(
        "--expected-remote", default=DEFAULT_REMOTE
    )
    factory_parser.add_argument("--output", required=True, type=Path)
    factory_parser.add_argument("--target-count", type=int, default=5)
    factory_parser.add_argument("--candidate-count", type=int, default=15)
    factory_parser.add_argument("--timeout-seconds", type=int, default=1800)
    factory_parser.add_argument(
        "--harbor-timeout-seconds", type=int, default=1800
    )

    for command_parser in (
        verify_parser,
        baseline_parser,
        analyze_parser,
        capabilities_parser,
    ):
        command_parser.add_argument(
            "--repo",
            required=True,
            type=Path,
            help="Path to the Git repository.",
        )

        command_parser.add_argument(
            "--base-commit",
            required=True,
            help="Expected 40-character base commit SHA.",
        )

        command_parser.add_argument(
            "--expected-remote",
            default=DEFAULT_REMOTE,
            help="Expected Git remote URL.",
        )

    baseline_parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Evidence directory outside the target repository.",
    )

    baseline_parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=1800,
        help="Maximum test execution time.",
    )

    analyze_parser.add_argument(
        "--package",
        help="Python package name. Automatically detected when unambiguous.",
    )

    analyze_parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="JSON report path outside the target repository.",
    )

    capabilities_parser.add_argument(
        "--package",
        help="Python package name. Automatically detected when unambiguous.",
    )

    capabilities_parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Capability inventory JSON path outside the target repository.",
    )
    return parser


def main() -> int:
    """Run the SpecMill command-line interface."""

    parser = build_parser()
    args = parser.parse_args()

    if args.command == "harbor-validate":
        try:
            report = validate_harbor_task(
                task_dir=args.task,
                output_dir=args.output,
                timeout_seconds=args.timeout_seconds,
            )
        except (HarborValidationError, OSError) as exc:
            print(f"HARBOR VALIDATION FAILED: {exc}", file=sys.stderr)
            return 1

        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["qualified"] else 1

    if args.command == "factory":
        try:
            provider = OpenAICompatibleProvider.from_environment()
            report = run_factory_pipeline(
                repository_path=args.repo,
                base_commit=args.base_commit,
                expected_remote=args.expected_remote,
                output_dir=args.output,
                provider=provider,
                target_count=args.target_count,
                candidate_count=args.candidate_count,
                timeout_seconds=args.timeout_seconds,
                harbor_timeout_seconds=args.harbor_timeout_seconds,
            )
        except Exception as exc:
            print(
                f"FACTORY FAILED: {type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            return 1

        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report.get("target_met") else 1

    if args.command == "verify":
        try:
            result = verify_repository(
                repository_path=args.repo,
                base_commit=args.base_commit,
                expected_remote=args.expected_remote,
            )
        except RepositoryVerificationError as exc:
            print(f"VERIFICATION FAILED: {exc}", file=sys.stderr)
            return 1

        print("REPOSITORY VERIFICATION PASSED")
        print(f"Repository: {result.root}")
        print(f"HEAD commit: {result.head_commit}")
        print(f"Base commit: {result.base_commit}")
        print(f"Remote: {result.origin_url}")
        print(f"Working tree clean: {result.working_tree_clean}")

        return 0

    if args.command == "baseline":
        try:
            report = run_baseline(
                repository_path=args.repo,
                base_commit=args.base_commit,
                output_dir=args.output,
                expected_remote=args.expected_remote,
                timeout_seconds=args.timeout_seconds,
            )
        except (
            BaselineExecutionError,
            RepositoryVerificationError,
        ) as exc:
            print(
                f"BASELINE VALIDATION FAILED: {exc}",
                file=sys.stderr,
            )
            return 1

        print(f"BASELINE STATUS: {report.status}")
        print(f"Repository: {report.repository}")
        print(f"Base commit: {report.base_commit}")
        print(f"Exit code: {report.exit_code}")
        print(f"Duration: {report.duration_seconds} seconds")
        print(f"Repository clean after execution: {report.repository_clean_after}")
        print(f"Execution log: {report.log_path}")
        print(f"JSON report: {report.report_path}")

        return 0 if report.status == "PASS" else 1
    if args.command == "capabilities":
        try:
            verification = verify_repository(
                repository_path=args.repo,
                base_commit=args.base_commit,
                expected_remote=args.expected_remote,
            )

            output_path = args.output.expanduser().resolve()

            try:
                output_path.relative_to(verification.root)
            except ValueError:
                pass
            else:
                raise CapabilityAnalysisError(
                    "Capability inventory must be saved outside "
                    "the target repository."
                )

            analysis = PythonRepositoryAdapter(
                package_name=args.package
            ).analyze(verification.root)

            inventory = build_capability_inventory(analysis)

            result = {
                "schema_version": "1.0",
                "repository": {
                    "name": verification.root.name,
                    "remote": verification.origin_url,
                    "base_commit": verification.base_commit,
                },
                "analysis": analysis.to_dict(),
                "capability_inventory": inventory.to_dict(),
            }

            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with output_path.open(
                "w",
                encoding="utf-8",
            ) as report_file:
                json.dump(
                    result,
                    report_file,
                    indent=2,
                    ensure_ascii=False,
                )

        except (
            RepositoryVerificationError,
            RepositoryAnalysisError,
            CapabilityAnalysisError,
            OSError,
        ) as exc:
            print(
                f"CAPABILITY ANALYSIS FAILED: {exc}",
                file=sys.stderr,
            )
            return 1

        print("CAPABILITY INVENTORY COMPLETED")
        print(f"Repository: {verification.root}")
        print(f"Base commit: {verification.base_commit}")
        print(f"Package: {inventory.package_name}")
        print(f"Symbols: {len(inventory.symbols)}")
        print(f"Test cases identified: {len(inventory.tests)}")
        print(f"Static evidence links: {len(inventory.evidence_links)}")
        print(f"Summary: {inventory.summary}")
        print(f"JSON report: {output_path}")
        print("Note: Static evidence links do not represent test coverage.")

        return 0

    if args.command == "analyze":
        try:
            verification = verify_repository(
                repository_path=args.repo,
                base_commit=args.base_commit,
                expected_remote=args.expected_remote,
            )

            output_path = args.output.expanduser().resolve()

            try:
                output_path.relative_to(verification.root)
            except ValueError:
                pass
            else:
                raise RepositoryAnalysisError(
                    "Analysis report must be saved outside the target repository."
                )

            analysis = PythonRepositoryAdapter(
                package_name=args.package
            ).analyze(verification.root)

            result = {
                "schema_version": "1.0",
                "repository": {
                    "name": verification.root.name,
                    "remote": verification.origin_url,
                    "base_commit": verification.base_commit,
                },
                "analysis": analysis.to_dict(),
            }

            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with output_path.open(
                "w",
                encoding="utf-8",
            ) as report_file:
                json.dump(
                    result,
                    report_file,
                    indent=2,
                    ensure_ascii=False,
                )

        except (
            RepositoryVerificationError,
            RepositoryAnalysisError,
            OSError,
        ) as exc:
            print(
                f"REPOSITORY ANALYSIS FAILED: {exc}",
                file=sys.stderr,
            )
            return 1

        class_count = sum(
            len(module["classes"])
            for module in analysis.modules
        )

        function_count = sum(
            len(module["functions"])
            for module in analysis.modules
        )

        print("REPOSITORY ANALYSIS COMPLETED")
        print(f"Repository: {verification.root}")
        print(f"Base commit: {verification.base_commit}")
        print(f"Python files: {analysis.python_file_count}")
        print(f"Modules: {len(analysis.modules)}")
        print(f"Classes: {class_count}")
        print(f"Top-level functions: {function_count}")
        print(f"Public API exports: {len(analysis.public_api)}")
        print(f"Lazy API names: {len(analysis.lazy_public_api)}")
        print(f"Test files: {len(analysis.test_files)}")
        print(f"JSON report: {output_path}")

        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())