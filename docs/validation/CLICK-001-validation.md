# CLICK-001 — Choice Aliases
## Harbor Validation Record

### Task metadata
- Task: specmill/click-choice-aliases
- Repository: pallets/click
- Base commit: cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
- Harbor version: 0.25.0
- Validation environment: Docker, isolated verifier

### Feature tests
Eight tests covering:
1. Alias resolution to canonical choices
2. Existing canonical choices
3. Case-insensitive aliases
4. Context token normalization
5. Shell completion
6. Unknown alias targets
7. Conflicts with canonical choices
8. Case-insensitive alias conflicts

### Regression tests
Seven existing upstream tests:
- test_choice_get_invalid_choice_message
- test_missing_choice
- test_case_insensitive_choice
- test_case_insensitive_choice_returned_exactly
- test_type_choice
- test_choice_normalization
- test_parameter[Choice ParamType]

### Final Harbor results

| Metric | NOP | Oracle |
|---|---:|---:|
| Regression passed | 7/7 | 7/7 |
| Regression failed | 0 | 0 |
| Feature passed | 0/8 | 8/8 |
| Feature failed | 8 | 0 |
| Reward | 0.0 | 1.0 |
| Exceptions | 0 | 0 |

### Validation interpretation
- NOP confirms that the new feature tests detect the absence of the proposed functionality.
- Oracle confirms that the reference implementation satisfies all feature tests.
- Both runs preserve all seven selected existing regression tests.
- Both runs completed without environment exceptions.

### Evidence locations

NOP:
specmill-evidence/harbor/nop-click-choice-aliases-v2/
2026-12-03__23-19-10/

Oracle:
specmill-evidence/harbor/oracle-click-choice-aliases-v2/
2026-12-03__23-29-29/

### Remaining validation work
- Mutation testing is recommended but not yet performed.
- This validates CLICK-001 only; it does not establish that SpecMill can automatically generate five tasks.
