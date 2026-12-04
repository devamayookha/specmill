# Reproducibility evidence

- Verdict: **PASS - all runs identical**
- Analyzer version: 0.3.1
- Repository: click at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Repository fingerprint (SHA-256, line-ending normalised): `3a514b0f8690bf56640eddba4fc9fb749e779dd954cd5d3172644af414d76e9f`
- Python: 3.14.4 (CPython)
- OS: Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43
- Checked at (UTC): 2026-12-04 09:13
- Runs compared: 3
- Run context: WSL Ubuntu, fresh Linux clone

## Command
```
python3 src/specmill/repro_check.py ../click --out /tmp/click-linux --runs 3 --run-by WSL Ubuntu, fresh Linux clone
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
