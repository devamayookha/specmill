# Reproducibility evidence

- Verdict: **PASS - all runs identical**
- Analyzer version: 0.3.0
- Repository: click at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Repository fingerprint (SHA-256, line-ending normalised): `3a514b0f8690bf56640eddba4fc9fb749e779dd954cd5d3172644af414d76e9f`
- Python: 3.12.2 (CPython)
- OS: Windows-11-10.0.26300-SP0
- Checked at (UTC): 2026-12-03 13:46
- Runs compared: 3

## Command
```
py src\specmill\repro_check.py ..\click --out docs\evidence\click-8.5.1 --runs 3 --top 12
```

## Output hashes (SHA-256)

| Run | repo_analysis.json | repo_analysis.md |
|---|---|---|
| 1 | `7b60a635d62f38fc84b334a28653d7d34f907c4d506c98e16a67c9999a246f26` | `8e9f22b3c3f888717b1a687eaf0299039fe76994c501a48e7724ae7c0dc0bb00` |
| 2 | `7b60a635d62f38fc84b334a28653d7d34f907c4d506c98e16a67c9999a246f26` | `8e9f22b3c3f888717b1a687eaf0299039fe76994c501a48e7724ae7c0dc0bb00` |
| 3 | `7b60a635d62f38fc84b334a28653d7d34f907c4d506c98e16a67c9999a246f26` | `8e9f22b3c3f888717b1a687eaf0299039fe76994c501a48e7724ae7c0dc0bb00` |

The analyzer writes no timestamps or machine paths into its outputs, so
identical hashes across runs (and across Windows/Linux, thanks to line-ending
normalisation) show the analysis is deterministic.
