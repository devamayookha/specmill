# SpecMill — Module Contracts

**Project:** Innodata AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory  
**Version:** 0.1  
**Status:** Proposed — team agreement and implementation pending.

---

# 1. Purpose

This document defines how SpecMill's modules communicate, what information they exchange, and which responsibilities belong to each module.

The objective is to allow team members to develop separate components without making incompatible assumptions.

These contracts apply to the initial prototype using Click 8.5.1. The factory should remain adaptable to other supported repositories.

# 2. Integration Principles

1. Modules must have clearly defined responsibilities.
2. Each module must receive documented inputs and return documented outputs.
3. Modules must not depend unnecessarily on another module's internal implementation.
4. Shared data structures must use consistent field names and types.
5. Failures must be reported explicitly rather than silently ignored.
6. Every generated task must start from the same pinned base commit.
7. Generated task implementations must remain isolated from one another.
8. No manually created task should be represented as automatically generated.
9. Model-generated results must pass quality checks before packaging and validation.

# 3. Shared Data Contracts

The following are proposed logical data structures. Their implementation may use Python dataclasses or equivalent typed structures. The team should agree on the implementation before coding.

## 3.1 Repository Configuration

Identifies the repository to be analysed.

| Field | Type | Description |
|---|---|---|
| repository_name | string | Repository identifier |
| repository_path | string | Local repository location |
| base_commit | string | Full 40-character commit SHA |
| adapter_name | string | Repository adapter to use |

Initial configuration:

- Repository: `pallets/click`
- Version: `8.5.1`
- Base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Adapter: `click`

## 3.2 Repository Profile

Produced by repository analysis.

| Field | Type | Description |
|---|---|---|
| repository_name | string | Repository identifier |
| base_commit | string | Verified starting commit |
| language | string | Primary programming language |
| test_runner | string | Existing test framework |
| install_command | string | Dependency installation command |
| test_command | string | Baseline test command |
| source_areas | list | Relevant source-code locations |
| test_areas | list | Relevant existing test locations |
| existing_capabilities | list | Identified repository functionality |

## 3.3 Baseline Report

Produced by baseline validation.

| Field | Type | Description |
|---|---|---|
| status | string | PASS or FAIL |
| base_commit | string | Tested commit |
| command | string | Command executed |
| summary | string | Test result summary |
| log_path | string | Location of execution log |

Generation must not proceed when the selected baseline fails its required checks.

## 3.4 Feature Candidate

Produced by feature discovery.

| Field | Type | Description |
|---|---|---|
| candidate_id | string | Unique candidate identifier |
| title | string | Proposed feature name |
| real_world_scenario | string | Practical use case |
| problem | string | Problem being addressed |
| proposed_behaviour | string | Required new behaviour |
| acceptance_criteria | list | Verifiable requirements |
| affected_areas | list | Relevant repository components |
| novelty_evidence | list | Evidence that the feature is absent |
| distinctness_notes | list | Differences from other candidates |
| status | string | Evaluation status |

A candidate must describe a genuine feature-development task, not a bug fix or cosmetic change.

## 3.5 Task Specification

Produced from an accepted feature candidate.

| Field | Type | Description |
|---|---|---|
| task_id | string | Unique task identifier |
| base_commit | string | Required starting commit |
| title | string | Task title |
| requirements | string | Complete feature requirements |
| acceptance_criteria | list | Expected observable behaviour |
| reference_patch_path | string | Reference implementation location |
| feature_tests_path | string | New feature-test location |
| regression_tests | list | Existing regression tests |
| environment_path | string | Task environment location |

## 3.6 Quality Report

Produced by the Quality Gates module.

| Field | Type | Description |
|---|---|---|
| task_id | string | Task being evaluated |
| structural_status | string | PASS, FAIL or REVIEW |
| requirements_status | string | PASS, FAIL or REVIEW |
| implementation_status | string | PASS, FAIL or REVIEW |
| test_status | string | PASS, FAIL or REVIEW |
| distinctness_status | string | PASS, FAIL or REVIEW |
| findings | list | Issues and supporting evidence |
| overall_status | string | PASS, FAIL or REVIEW |

A REVIEW result means human assessment is needed. It must not be treated as an automatic pass.

# 4. Module Input and Output Contracts

## 4.1 Repository Manager and Adapter

**Primary responsibility:** Kanisha / integration.

**Input:**
- Repository configuration.
- Selected repository adapter.

**Output:**
- Verified repository working copy.
- Repository profile.
- Repository metadata.

**Contract:**
- Confirm repository identity and base commit.
- Isolate task workspaces.
- Prevent modifications from one generated task affecting another.
- Delegate repository-specific operations to the adapter.

## 4.2 Repository Analyzer and Baseline Validator

**Primary responsibility:** Kanisha, with Harshan supporting test execution.

**Input:**
- Verified working copy.
- Repository adapter.

**Output:**
- Repository profile.
- Baseline report.
- Relevant source and test evidence.

**Contract:**
- Identify existing capabilities.
- Identify relevant modules and tests.
- Determine installation and test commands.
- Run baseline tests.
- Preserve execution logs.

## 4.3 Feature Discovery and Candidate Evaluator

**Primary responsibility:** Kanisha.

**Input:**
- Repository profile.
- Source-code and test evidence.
- Existing capability information.

**Output:**
- Feature candidate collection.
- Candidate evaluation results.
- Selected candidate set.

**Contract:**
- Generate realistic feature-development opportunities.
- Identify the practical problem being addressed.
- Check whether proposed behaviour already exists.
- Evaluate feasibility and repository fit.
- Compare candidates for substantive behavioural differences.
- Provide supporting evidence and flag uncertain claims.

The selected set must contain five genuinely distinct candidates.

## 4.4 Task Generator

**Primary responsibility:** Kanisha.

**Input:**
- Accepted feature candidate.
- Repository profile.
- Base repository working copy.

**Output:**
- Task specification.
- `instruction.md` content.
- Reference implementation patch.
- New feature tests.
- Regression-test references.

**Contract:**
- Generate all task components from the candidate specification.
- Keep requirements independent of the reference solution.
- Follow repository conventions.
- Produce a patch against the recorded base commit.
- Keep implementation changes isolated to the task.

## 4.5 Quality Gates

**Owner:** Devamayookha.

**Input:**
- Task specification.
- Generated instructions.
- Reference patch.
- Feature tests.
- Regression-test references.
- Repository profile.

**Output:**
- Structured quality report.
- PASS, FAIL or REVIEW findings.
- Supporting evidence references.

**Contract:**

Check:

1. Required task components are present.
2. Requirements are clear and testable.
3. The scenario is meaningful.
4. The task is feature development, not a bug fix.
5. The feature is absent from the selected baseline, with evidence.
6. The reference implementation matches the specification.
7. Feature tests verify observable behaviour.
8. Regression tests protect existing functionality.
9. The task is substantively different from the other selected tasks.
10. The base commit is correct.

Quality Gates must reject objective failures. Claims about novelty and meaningful variation must not be accepted solely because a model says they are valid.

## 4.6 Package Builder

**Primary responsibility:** Kanisha / integration.

**Input:**
- Accepted task specification.
- Reference patch.
- Feature tests.
- Regression-test references.
- Repository metadata.

**Output:**
- Complete Harbor-compatible task directory.

**Contract:**

Create the required structure:

```text
task_XX/
├── instruction.md
├── solution/
├── tests/
│   ├── fail_to_pass.json
│   └── pass_to_pass.json
├── environment/
│   └── Dockerfile
└── task.toml
```

The builder must use the verified Harbor 0.25.x-compatible format. Exact metadata and test-mapping schemas must be checked against the installed version.

## 4.7 Harbor Validator and Evidence Collector

**Primary responsibility:** Harshan.

**Input:**
- Complete task directory.
- Docker environment.
- Harbor configuration.

**Output:**
- NOP validation result.
- Oracle validation result.
- Test execution logs.
- Evidence report.
- Mutation-check results.

**Contract:**
- Verify that the task environment builds.
- Run the required NOP validation.
- Run the required Oracle validation.
- Confirm regression tests pass.
- Preserve logs and execution evidence.
- Run feature-removal checks where supported.

Expected results:

| Validation | Expected reward |
|---|---:|
| NOP | 0.0 |
| Oracle | 1.0 |

Any regression-test failure invalidates the task's expected successful validation.

# 5. Standard Status Values

Modules should use consistent status values.

| Status | Meaning |
|---|---|
| PASS | Check completed successfully |
| FAIL | Check failed |
| REVIEW | Human assessment required |
| NOT_RUN | Check has not been executed |

A missing result must never be silently converted into PASS.

# 6. Module Dependency Direction

The intended dependency flow is:

```text
CLI / Orchestrator
       |
       v
Repository Manager
       |
       v
Repository Adapter
       |
       v
Analyzer and Baseline Validator
       |
       v
Feature Discovery
       |
       v
Candidate Evaluator
       |
       v
Task Generator
       |
       v
Package Builder
       |
       v
Quality Gates
       |
       v
Harbor Validator
       |
       v
Evidence Collector
```

The orchestrator coordinates execution. It should not contain repository-specific logic or duplicate the internal validation logic of individual modules.

# 7. Proposed Team Ownership

This division is proposed and must be confirmed by all three team members.

| Team member | Main responsibility |
|---|---|
| Kanisha | Repository integration, orchestration, feature discovery and task generation |
| Devamayookha | Quality Gates, requirements traceability and task-quality evaluation |
| Harshan | Feature and regression-test validation, Docker, Harbor execution and evidence |

All team members are responsible for reviewing integration and fixing cross-module issues.

# 8. Integration Rules

Before independent implementation begins:

1. Confirm the shared data structures.
2. Confirm module ownership.
3. Agree on function names and input/output formats.
4. Agree on the project directory structure.
5. Agree on error handling.
6. Establish a shared integration branch or pull-request workflow.

Each module must provide:

- Its public interface.
- A short usage example.
- A successful test case.
- A failure test case.
- Clear setup instructions.

Do not create duplicate implementations of shared functionality.

# 9. Scope Control

The initial prototype prioritises:

- One supported target repository: Click 8.5.1.
- Five distinct generated feature tasks.
- Automated task-package creation.
- Integrated Quality Gates.
- Harbor NOP and Oracle validation.
- Reproducible evidence.

Additional repository adapters, dashboards and advanced evaluation features are future extensions unless they are required to complete the working prototype.

---

**Contract status:** Proposed — awaiting team agreement.

**Next milestone:** Confirm shared interfaces and ownership before creating implementation modules.