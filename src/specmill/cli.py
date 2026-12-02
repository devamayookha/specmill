"""Command-line interface for SpecMill."""

import argparse
import sys
from pathlib import Path

from specmill.baseline import (
    BaselineExecutionError,
    run_baseline,
)
from specmill.repository import (
    RepositoryVerificationError,
    verify_repository,
)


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

    for command_parser in (verify_parser, baseline_parser):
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
        help="Maximum test execution time (default: 1800).",
    )

    return parser


def main() -> int:
    """Run the SpecMill command-line interface."""
    parser = build_parser()
    args = parser.parse_args()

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
            print(f"BASELINE VALIDATION FAILED: {exc}", file=sys.stderr)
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

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())