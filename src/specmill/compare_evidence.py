#!/usr/bin/env python3
"""
compare_evidence.py - compare two evidence folders made by repro_check.py
(for example one from Windows and one from Linux) and write CROSS_PLATFORM.md.

Usage (Windows PowerShell, from the SpecMill repo root)
    py src\\specmill\\compare_evidence.py docs\\evidence\\click-8.5.1 docs\\evidence\\click-8.5.1-linux

The verdict is PASS only if both folders analyzed the same repository commit and
fingerprint AND every analyzer output file is byte-identical (SHA-256).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

FILES = ("repo_analysis.json", "repo_analysis.md")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def field(text: str, label: str) -> str:
    m = re.search(rf"^- {re.escape(label)}: (.*)$", text, re.M)
    return m.group(1).strip() if m else "unknown"


def load(folder: Path) -> dict:
    report = (folder / "REPRODUCIBILITY.md").read_text(encoding="utf-8")
    data = json.loads((folder / "repo_analysis.json").read_text(encoding="utf-8"))
    return {
        "folder": folder.as_posix(),
        "os": field(report, "OS"), "python": field(report, "Python"),
        "context": field(report, "Run context"),
        "verdict": field(report, "Verdict"),
        "analyzer": data["analyzer_version"],
        "commit": data["repo"]["git_commit"],
        "fingerprint": data["repo"]["fingerprint_sha256"],
        "hashes": {name: sha256(folder / name) for name in FILES},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Compare two reproducibility evidence folders")
    ap.add_argument("folder_a")
    ap.add_argument("folder_b")
    ap.add_argument("--out", default=None, help="default: <parent of folder_a>/CROSS_PLATFORM.md")
    args = ap.parse_args()

    a, b = load(Path(args.folder_a)), load(Path(args.folder_b))
    problems = []
    for key, label in (("analyzer", "analyzer version"), ("commit", "repository commit"),
                       ("fingerprint", "repository fingerprint")):
        if a[key] != b[key]:
            problems.append(f"different {label}: {a[key]} vs {b[key]}")
    for name in FILES:
        if a["hashes"][name] != b["hashes"][name]:
            problems.append(f"{name} differs")
    same_os = a["os"].split("-")[0] == b["os"].split("-")[0]
    identical = not problems
    verdict = "PASS - outputs byte-identical" if identical else "FAIL - " + "; ".join(problems)
    if identical and same_os:
        verdict += " (note: both runs report the same operating system)"

    L = ["# Cross-platform consistency", "", f"- Verdict: **{verdict}**", "",
         "| | Evidence A | Evidence B |", "|---|---|---|"]
    for label, key in (("Folder", "folder"), ("OS", "os"), ("Python", "python"),
                       ("Run context", "context"), ("Analyzer", "analyzer"),
                       ("Commit", "commit"), ("Fingerprint", "fingerprint")):
        L.append(f"| {label} | {a[key]} | {b[key]} |")
    for name in FILES:
        L.append(f"| {name} SHA-256 | `{a['hashes'][name]}` | `{b['hashes'][name]}` |")
    out = Path(args.out) if args.out else Path(args.folder_a).parent / "CROSS_PLATFORM.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L) + "\n")
    print(("PASS" if identical else "FAIL") + f": wrote {out}")
    return 0 if identical else 2


if __name__ == "__main__":
    sys.exit(main())
