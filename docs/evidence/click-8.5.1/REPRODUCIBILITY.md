# Reproducibility evidence

- Verdict: **PASS - all runs identical**
- Analyzer version: 0.3.1
- Repository: click at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Repository fingerprint (SHA-256, line-ending normalised): `3a514b0f8690bf56640eddba4fc9fb749e779dd954cd5d3172644af414d76e9f`
- Python: 3.12.2 (CPython)
- OS: Windows-11-10.0.26300-SP0
- Checked at (UTC): 2026-12-04 09:05
- Runs compared: 3
- Run context: Windows 11 native, Kanisha laptop

## Command
```
py src\specmill\repro_check.py ..\click --out docs\evidence\click-8.5.1 --runs 3 --run-by Windows 11 native, Kanisha laptop
```

## Output hashes (SHA-256)

| Run | repo_analysis.json | repo_analysis.md |
|---|---|---|
| 1 | `35d6e9a67725436cfbcbbc4e3864dd383cc537eca9cd2e93c3e2a4ddeaa53742` | `836a08cf5d2063963c6ecbd66f656594d14dd0cb66086b0f435d12e40081aefb` |
| 2 | `35d6e9a67725436cfbcbbc4e3864dd383cc537eca9cd2e93c3e2a4ddeaa53742` | `836a08cf5d2063963c6ecbd66f656594d14dd0cb66086b0f435d12e40081aefb` |
| 3 | `35d6e9a67725436cfbcbbc4e3864dd383cc537eca9cd2e93c3e2a4ddeaa53742` | `836a08cf5d2063963c6ecbd66f656594d14dd0cb66086b0f435d12e40081aefb` |

The analyzer writes no timestamps or machine paths into its outputs, so
identical hashes across runs on this machine show the analysis is deterministic here.
This report makes no claim about other operating systems. Cross-platform
consistency is documented in CROSS_PLATFORM.md (made by compare_evidence.py)
only when evidence from a second operating system is available.
