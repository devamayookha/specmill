# SpecMill — Requirements Traceability

**Project:** Innodata AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory  
**Target repository:** pallets/click  
**Selected starting version:** Click 8.5.1  
**Base commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`  
**Status:** Requirements documented; implementation pending.

---

## 1. Project Objective

Build a reusable automated task factory that analyses an existing open-source software repository and produces five distinct, realistic feature-development task packages.

The factory must automate task generation rather than rely on manually handcrafted tasks. Each task must describe new feature development or a change to existing behaviour. Bug-fix tasks are out of scope.

## 2. Official Requirements Traceability

| ID | Official requirement | SpecMill implementation approach | Verification evidence |
|---|---|---|---|
| R01 | Build an automated task factory pipeline. | Implement an end-to-end repository-to-task generation pipeline. | Runnable end-to-end demonstration. |
| R02 | Use exactly one of the three permitted starting repositories. | Use `pallets/click`. | Repository URL and selected commit recorded. |
| R03 | Start from a real, stable commit where existing tests pass. | Pin Click 8.5.1 to the selected 40-character commit SHA. | Baseline test logs and commit metadata. |
| R04 | Generated features must not already exist upstream. | Inspect the selected baseline and verify candidate feature absence. | Source inspection and negative feature tests. |
| R05 | Generate five substantively different tasks. | Use feature discovery and distinctness evaluation before task selection. | Five task specifications and comparison report. |
| R06 | Tasks must not be bug fixes. | Restrict accepted candidates to feature development or behaviour changes. | Task specification review. |
| R07 | Pipeline implementation can use any language, but generated tasks must use the target repository's language, dependencies and test runner. | Implement the factory in Python; generated Click tasks use Python and pytest. | Environment and execution logs. |
| R08 | Every task must follow the specified Harbor package structure. | Build all five required package components for every task. | Package structure validation. |
| R09 | Use Harbor version 0.25.x. | Integrate Harbor-compatible packaging and validation. | Installed version and validation logs. |
| R10 | Use Docker for isolated task execution. | Provide a Dockerfile for every generated task. | Successful Docker builds and Harbor runs. |
| R11 | Keep model API keys in environment variables. | Load credentials through environment configuration; never commit secrets. | Secret-handling review and repository checks. |
| R12 | NOP validation must produce reward 0.0. | Run the task without applying the reference implementation. | Harbor NOP execution report. |
| R13 | Oracle validation must produce reward 1.0. | Apply the reference implementation and run all required tests. | Harbor Oracle execution report. |
| R14 | Preserve existing regression behaviour. | Include regression tests and verify they pass after the reference implementation. | Regression test results. |
| R15 | Provide complete submission evidence and documentation. | Maintain runnable code, sample tasks, validation evidence, technical documentation and a walkthrough demo. | Final submission checklist and deliverables. |

## 3. Required Task Package Structure

Every generated task must contain:

```text
task_XX/
├── instruction.md
├── solution/
├── tests/
│   ├── fail_to_pass.json
│   ├── pass_to_pass.json
│   └── ...
├── environment/
│   └── Dockerfile
└── task.toml
```

### Component responsibilities

**instruction.md**
- Complete feature requirement document.
- Must be sufficiently clear for an AI coding agent to implement the feature.
- This is the only file visible to the evaluated coding system.

**solution/**
- Reference implementation supplied as a code patch.

**tests/**
- New feature tests.
- List of existing regression tests.
- Test runners.
- `fail_to_pass.json`.
- `pass_to_pass.json`.

**environment/**
- Dockerfile.
- Builds the selected repository from the recorded base commit.

**task.toml**
- Repository details.
- Full base commit hash.
- Licensing information and required task metadata.

## 4. Harbor Validation Requirements

Harbor version: `0.25.x`

### Baseline — NOP validation

```bash
harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y
```

Expected result: **0.0 reward**

The repository remains unchanged. Feature tests should fail, while existing regression tests should pass.

### Reference implementation — Oracle validation

```bash
harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y
```

Expected result: **1.0 reward**

The reference implementation is applied, and all feature and regression tests should pass.

### Reward interpretation

- If any regression test fails, reward is 0.0.
- If all feature tests pass, reward is 1.0.
- Partial feature-test success produces a proportional reward.
- A null reward indicates an environmental crash.

## 5. Submission Deliverables

| Deliverable | SpecMill evidence |
|---|---|
| Runnable source code | Public GitHub repository with setup and execution instructions. |
| Sample outputs | Five inspectable generated task packages. |
| Validation evidence | Test logs, execution metrics, failure cases and documented manual fixes. |
| Technical explanation | Architecture, design decisions, assumptions, reused components, model choices and task variation strategy. |
| Walkthrough demo | Video demonstrating the pipeline operating end-to-end. |

Mutation testing is strongly recommended to demonstrate that generated tests detect deliberately broken implementations.

## 6. Scope and Administrative Constraints

- Teams may contain 1–4 participants.
- Security-related feature development is permitted.
- Tasks creating or exploiting vulnerabilities are out of scope.
- Tests must not require external network access or real credentials.
- Models and tools used must be declared in the technical documentation.
- Automated pipeline reliability takes priority over manual correction of generated outputs.

## 7. SpecMill Quality Assurance Strategy

The following are proposed engineering controls, not additional official requirements.

1. **Repository integrity:** Verify the selected base commit and repository state.
2. **Feature validity:** Reject bug fixes and features already present at the baseline.
3. **Feature distinctness:** Detect semantic and behavioural overlap between the five candidates.
4. **Specification quality:** Check that instructions are complete, clear and testable.
5. **Implementation completeness:** Check reference patch availability and applicability.
6. **Test integrity:** Check feature tests, regression tests and test mappings.
7. **Package integrity:** Check required files, Docker configuration and task metadata.
8. **Harbor validation:** Record NOP and Oracle results.
9. **Evidence integrity:** Preserve logs, reports and reproducible execution details.

Semantic novelty and meaningful task variation require more than structural file checks. They must be evaluated using evidence from the source repository and task behaviour.

## 8. Current Project Status

| Area | Status |
|---|---|
| GitHub repository | Created |
| Local development environment | Set up |
| Target repository | Selected: Click 8.5.1 |
| Starting commit | Pinned |
| Baseline Click tests | Passed on Windows |
| Requirements traceability | Documented |
| Architecture specification | Pending |
| Task factory implementation | Pending |
| Quality Gates implementation | Pending |
| Harbor validation | Pending |
| Five generated task packages | Pending |
| Final demo and documentation | Pending |

## 9. Critical Feature-Presence Acceptance Criterion

Every generated task must prove that its feature is genuinely implemented
and that its tests can detect the absence of that feature.

Required behaviour:

1. On the original, unmodified base commit:
   - New feature tests must fail.
   - Existing regression tests must pass.
   - Harbor NOP reward must be 0.0.

2. After applying the reference implementation:
   - New feature tests must pass.
   - Existing regression tests must pass.
   - Harbor Oracle reward must be 1.0.

3. After removing or reverting the generated feature:
   - New feature tests must fail again.
   - Tests must detect the missing behaviour.

4. Tests must verify observable feature behaviour, not merely the
   presence of files, classes, methods or implementation details.

5. SpecMill must reject generated tasks whose tests cannot distinguish
   between an implemented feature and a missing feature.

This is a critical acceptance criterion for task validity and test integrity.

## 10. Clean Baseline and Independent Task Generation

- Every task must start from the same selected, unmodified base commit.
- Each task must be generated in an independent working copy or worktree.
- No task may inherit another task's reference implementation.
- The original repository's existing test suite must pass at baseline.
- Generated features must be absent from the selected upstream commit.
- Record the full base commit SHA in every task.toml.

## 11. Test Integrity and Mutation Validation

- Feature tests must detect observable feature behaviour.
- Removing the reference implementation must cause feature tests to fail.
- Tests must not pass merely because files or method names exist.
- Regression tests must continue passing after feature implementation.
- Record mutation-test results and validation failures.

## 12. Reproducibility and Environment

- Git must be installed and available.
- Docker must be running.
- Harbor version must be 0.25.x.
- Generated tasks must use Click's Python environment and pytest.
- No external network access or real credentials may be required by tests.
- API credentials must never be committed to the repository.

## 13. Evidence and Technical Disclosure

- Preserve test logs and execution metrics.
- Record failure cases and document manual fixes.
- Declare all models, coding agents and tools used.
- Document assumptions, reused components and task variation methodology.
- Produce an end-to-end walkthrough video.

---

**Source:** Innodata AI Hackathon — Participant Guide & Technical Specifications, Track 1.