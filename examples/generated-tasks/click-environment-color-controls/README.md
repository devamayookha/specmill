# Click Environment Color Controls

## Overview

Adds `NO_COLOR` and `FORCE_COLOR` environment-based defaults to Click's
existing color-resolution behaviour.

## Repository Baseline

- Repository: https://github.com/pallets/click
- Version: Click 8.5.1
- Base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Language: Python
- Test framework: pytest

## Feature Behaviour

- Non-empty `NO_COLOR` disables color.
- Non-empty `FORCE_COLOR` enables color, including value `0`.
- `NO_COLOR` takes precedence when both variables are non-empty.
- Empty values are ignored.
- Explicit color arguments and context settings take precedence.
- Existing TTY and Jupyter detection remains the fallback.

## Harbor Validation

Both trials completed successfully with zero exceptions.

| Validation | Regression | Feature | Reward |
|---|---:|---:|---:|
| NOP | 10/10 passed | 0/5 passed | 0.0 |
| Oracle | 10/10 passed | 5/5 passed | 1.0 |

Evidence is retained under:

- `artifacts/harbor-validation/click-environment-color-controls-nop-evidence/`
- `artifacts/harbor-validation/click-environment-color-controls-oracle/`

## Package Structure

- `instruction.md`: Feature requirements.
- `task.toml`: Harbor task configuration.
- `environment/`: Pinned Click baseline environment.
- `solution/reference.patch`: Reference implementation.
- `solution/solve.sh`: Applies the reference patch.
- `tests/`: Feature tests, regression tests, manifests and test runner.

## Test Split

- Feature tests: 5
- Regression tests: 10
