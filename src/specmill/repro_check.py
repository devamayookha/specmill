#!/usr/bin/env python3
"""
repro_check.py - reproducibility evidence for the SpecMill repo analyzer.

Runs the analyzer N times on the same repository into temporary folders,
compares SHA-256 hashes of every output, and writes REPRODUCIBILITY.md
(plus the analyzer outputs themselves) into --out.

Usage (Windows PowerShell, from the SpecMill repo root)
    py src\\specmill\\repro_check.py ..\\click --out docs\\evidence\\click-8.5.1 --runs 3
"""
from __future__ import annotations

import argparse
import hashlib
import platform
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_repo as ar  # noqa: E402

OUTPUT_FILES = ("repo_analysis.json", "repo_analysis.md")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Check that analyzer output is reproducible")
    ap.add_argument("repo")
    ap.add_argument("--out", required=True, help="evidence folder to write")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--run-by", default="", help="free-text run context for the report")
    args = ap.parse_args()

    root, out = Path(args.repo), Path(args.out)
    if not root.is_dir():
        print(f"ERROR: '{args.repo}' is not a folder", file=sys.stderr)
        return 1
    if args.runs < 2:
        print("ERROR: --runs must be at least 2", file=sys.stderr)
        return 1

    rows, summary = [], None
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(1, args.runs + 1):
            run_dir = Path(tmp) / f"run{i}"
            summary = ar.run_analysis(root, run_dir, top_n=args.top)
            rows.append({name: sha256(run_dir / name) for name in OUTPUT_FILES})
        out.mkdir(parents=True, exist_ok=True)
        for name in OUTPUT_FILES:
            shutil.copyfile(Path(tmp) / "run1" / name, out / name)

    identical = all(r == rows[0] for r in rows)
    repo = summary["repo"]
    launcher = "py" if platform.system() == "Windows" else "python3"
    cmd = f"{launcher} " + " ".join(sys.argv)
    L = [
        "# Reproducibility evidence", "",
        f"- Verdict: **{'PASS - all runs identical' if identical else 'FAIL - outputs differ'}**",
        f"- Analyzer version: {summary['analyzer_version']}",
        f"- Repository: {repo['name']} at commit `{repo['git_commit']}`",
        f"- Repository fingerprint (SHA-256, line-ending normalised): `{repo['fingerprint_sha256']}`",
        f"- Python: {sys.version.split()[0]} ({platform.python_implementation()})",
        f"- OS: {platform.platform()}",
        f"- Checked at (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
        f"- Runs compared: {args.runs}",
        *([f"- Run context: {args.run_by}"] if args.run_by else []), "",
        "## Command", "```", cmd, "```", "",
        "## Output hashes (SHA-256)", "",
        "| Run | repo_analysis.json | repo_analysis.md |", "|---|---|---|",
    ]
    for i, r in enumerate(rows, 1):
        L.append(f"| {i} | `{r['repo_analysis.json']}` | `{r['repo_analysis.md']}` |")
    L += ["", "The analyzer writes no timestamps or machine paths into its outputs, so",
          "identical hashes across runs on this machine show the analysis is deterministic here.",
          "This report makes no claim about other operating systems. Cross-platform",
          "consistency is documented in CROSS_PLATFORM.md (made by compare_evidence.py)",
          "only when evidence from a second operating system is available."]
    with open(out / "REPRODUCIBILITY.md", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")

    print(f"{'PASS' if identical else 'FAIL'}: {args.runs} runs, "
          f"json hash {rows[0]['repo_analysis.json'][:16]}...")
    print(f"Wrote {out / 'REPRODUCIBILITY.md'}")
    return 0 if identical else 2


if __name__ == "__main__":
    sys.exit(main())
