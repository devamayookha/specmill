# Sample Task Packages — Harbor Validation

- Validation date: 2026-12-06
- Repository: pallets/click
- Baseline commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Harbor version: 0.25.0
- Packages validated: 5
- Qualified packages: 5
- Feature-test entries: 65
- Regression-test entries: 44
- NOP validations: 5/5 passed, reward 0.0
- Oracle validations: 5/5 passed, reward 1.0

| Task package | Feature tests | Regression tests | NOP | Oracle | Qualified |
|---|---:|---:|---|---|---|
| click-choice-aliases-rebuilt | 8 | 7 | PASS (0.0) | PASS (1.0) | True |
| click-config-file-source | 19 | 9 | PASS (0.0) | PASS (1.0) | True |
| click-default-subcommand | 12 | 9 | PASS (0.0) | PASS (1.0) | True |
| click-environment-color-controls | 5 | 10 | PASS (0.0) | PASS (1.0) | True |
| click-response-file-expansion | 21 | 9 | PASS (0.0) | PASS (1.0) | True |

## Evidence scope

This record documents Harbor NOP and Oracle validation of five prepared sample task packages against the pinned Click baseline.

It establishes package-level validation results. It does not, by itself, establish that the current SpecMill factory pipeline autonomously generated these five packages.
