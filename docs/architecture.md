# SpecMill — System Architecture

**Project:** Innodata AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory  
**Project repository:** https://github.com/devamayookha/specmill
**Target repository:** `pallets/click`  
**Target version:** Click 8.5.1  
**Base commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`  
**Architecture status:** Proposed — implementation pending.

---

# 1. Architecture Objective

SpecMill is a reusable automated software-engineering task factory.

Its purpose is to analyse an existing software repository and generate realistic, distinct and verifiable feature-development tasks.

The factory must automate the process rather than depend on manually handcrafted task packages.

Each generated task must contain:

1. Clear, achievable feature requirements.
2. A reference implementation.
3. New feature tests.
4. Existing regression-test references.
5. A runnable task environment.
6. Harbor-compatible metadata and validation.

The first demonstration will use Click 8.5.1. However, repository-specific operations must be separated from the general task-factory logic.

The architecture must support reuse without unnecessarily expanding the first prototype beyond the competition's scope.

# 2. High-Level Architecture

```text
                    USER INPUT
                        |
                        v
                 FACTORY CLI
                        |
                        v
              REPOSITORY MANAGER
                        |
                        v
               REPOSITORY ADAPTER
                        |
                        v
                BASELINE CHECK
                        |
                        v
                REPOSITORY ANALYSIS
                        |
                        v
              REAL-WORLD SCENARIO
                   DISCOVERY
                        |
                        v
              FEATURE CANDIDATE
                  GENERATION
                        |
                        v
              DISTINCTNESS REVIEW
                        |
                        v
                TASK SELECTION
                        |
                        v
              TASK PACKAGE GENERATION
                        |
              +---------+---------+
              |         |         |
              v         v         v
         Requirements Solution  Tests
              |         |         |
              +---------+---------+
                        |
                        v
                PACKAGE ASSEMBLY
                        |
                        v
                 QUALITY GATES
                        |
                        v
                HARBOR VALIDATION
                   /         \
                  v           v
                 NOP        ORACLE
                  \           /
                   \         /
                    v       v
               VALIDATION REPORT
                        |
                        v
                FIVE TASK PACKAGES
```

# 3. Architectural Components

## 3.1 Factory CLI and Configuration

**Purpose:** Provide a repeatable way to execute the factory.

Responsibilities:

- Accept repository location and configuration.
- Identify the selected repository and base commit.
- Accept the required task count.
- Specify the output directory.
- Load model configuration securely.
- Start and coordinate the generation pipeline.

Proposed input:

- Local repository path.
- Repository identification.
- Base commit SHA.
- Number of tasks to generate.
- Output location.
- Model configuration, when required.

The first prototype will prioritise a command-line interface.

A web dashboard is optional and must not delay the working pipeline.

## 3.2 Repository Manager

**Purpose:** Manage the target repository and preserve baseline integrity.

Responsibilities:

- Check repository identity.
- Verify Git availability.
- Inspect the working-tree state.
- Check out the pinned base commit in an isolated working copy.
- Record the full commit SHA.
- Ensure tasks are generated independently.
- Preserve the original repository without unintended modifications.

Each generated task must start from the same original base commit.

No generated task may inherit another task's implementation.

## 3.3 Repository Adapter and Analyzer

**Purpose:** Understand the target repository.

The general factory must not depend on Click-specific source paths or assumptions.

A repository adapter provides repository-specific information and operations.

Proposed adapter responsibilities:

- Identify programming language and package manager.
- Identify the repository's test runner.
- Inspect source-code structure.
- Identify important modules and public APIs.
- Inspect existing tests.
- Identify existing capabilities.
- Provide commands for installing dependencies and running tests.

The first implementation will be a Click adapter.

The adapter contract should allow other compatible repository adapters to be added later.

## 3.4 Baseline Validator

**Purpose:** Establish that the selected starting repository is valid before task generation.

Responsibilities:

- Verify the pinned base commit.
- Ensure the starting repository is unmodified.
- Install the required dependencies.
- Run the repository's existing test suite.
- Preserve baseline test logs.
- Stop generation if the baseline is invalid.

For Click, the target execution environment must use Python and pytest.

The previously recorded Windows baseline result is useful evidence, but Docker-based validation must also be established.

## 3.5 Real-World Scenario and Feature Discovery

**Purpose:** Identify meaningful software-development opportunities.

The system must not invent feature requests without understanding the repository and the practical problem being addressed.

Candidate discovery should consider:

- Actual developer workflows.
- User or application requirements.
- Missing capabilities in the selected baseline.
- Relevant existing source-code abstractions.
- Existing issues, documentation and development patterns where useful.
- Architectural feasibility.

Every accepted candidate should explain:

1. Who needs the feature?
2. What practical problem are they facing?
3. What does the existing repository fail to provide?
4. What new behaviour is required?
5. Why is the feature appropriate for this repository?
6. How can its behaviour be tested?

Candidates must represent legitimate feature development or changes to existing behaviour.

Bug-fix tasks are excluded.

## 3.6 Feature Candidate Evaluation and Distinctness

**Purpose:** Select five substantively different task candidates.

Evaluation dimensions:

- Practical usefulness.
- Feature novelty at the pinned baseline.
- Architectural fit.
- Implementation feasibility.
- Independent testability.
- Regression risk.
- Behavioural distinctness.

The system must identify overlapping candidates before final selection.

Changing names, descriptions or scenarios alone does not establish meaningful variation.

The final five tasks should differ in their actual behaviours, rules, constraints or interactions.

Semantic distinctness requires reasoned evaluation and supporting evidence. It cannot be guaranteed by simple string comparison.

## 3.7 Task Generator

**Purpose:** Turn an approved feature candidate into a complete task package.

The task generator must produce three fundamental elements.

### A. Requirements

- Real-world development scenario.
- Feature objective.
- Functional behaviour.
- Acceptance criteria.
- Input and output expectations.
- Relevant constraints and edge cases.
- Error behaviour.
- Non-goals and scope boundaries.

The instructions must be understandable to an AI coding agent without revealing the reference solution.

### B. Reference Implementation

- Implement the specified feature.
- Follow the target repository's existing architecture.
- Avoid unrelated refactoring.
- Produce a reproducible patch against the base commit.
- Verify that the patch applies cleanly.

### C. Tests

- New feature tests.
- Positive and negative cases.
- Relevant edge cases.
- Existing regression-test references.
- Test execution instructions.
- Required Harbor test mappings.

Tests must verify observable behaviour rather than merely checking internal implementation details.

## 3.8 Package Builder

**Purpose:** Assemble generated task components into the required Harbor-compatible directory structure.

Expected structure:

```text
task_XX/
├── instruction.md
├── solution/
│   └── patch.diff
├── tests/
│   ├── fail_to_pass.json
│   ├── pass_to_pass.json
│   └── ...
├── environment/
│   └── Dockerfile
└── task.toml
```

The exact Harbor metadata schema and required fields must be verified against the selected Harbor version before implementation.

The builder must preserve repository licensing and record the full base commit SHA.

## 3.9 Quality Gates

**Owner:** Devamayookha

**Purpose:** Prevent incomplete, invalid or inadequately verified task packages from being accepted.

Quality Gates must inspect the complete package before Harbor validation.

### Structural validation

- Required files and directories exist.
- Metadata is valid.
- Base commit is recorded correctly.
- Reference patch is present.
- Dockerfile is present.
- Test mappings are valid.
- Required instructions are present.

### Task-quality validation

- Requirements are clear and achievable.
- Real-world scenario is credible.
- Feature is genuinely new at the selected baseline.
- Task represents feature development rather than a bug fix.
- Reference implementation corresponds to the specification.
- Tests verify the specified behaviour.

### Distinctness validation

- Five candidates differ in actual behaviour.
- Superficial wording variations are rejected.
- Overlapping requirements are identified.
- Each task is independently testable.

### Evidence validation

- Baseline results are recorded.
- Feature-test results are recorded.
- Regression-test results are recorded.
- Reference patch application is recorded.
- Harbor results are available.
- Mutation-test results are retained.

Quality Gates should return structured PASS, FAIL and REVIEW findings.

Structural and objectively testable failures can be rejected automatically.

Semantic novelty and meaningful variation must include evidence and may require human review. A validator must not claim to prove something it cannot reliably establish.

## 3.10 Harbor Validator and Evidence Collector

**Purpose:** Execute official task validation and preserve evidence.

Required framework:

Harbor 0.25.x.

Required environment:

- Docker.
- Git.
- Python.
- Click dependencies.
- pytest.
- Harbor CLI.

### NOP validation

```bash
harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y
```

Expected reward: 0.0.

Feature tests must fail because the original repository does not contain the new feature. Existing regression tests should pass.

### Oracle validation

```bash
harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y
```

Expected reward: 1.0.

The reference implementation is applied and all feature and regression tests must pass.

### Mutation validation

As an additional engineering check:

- Deliberately remove or revert the feature implementation.
- Run the feature tests again.
- Confirm that they detect the missing behaviour.
- Record the result.

### Evidence collection

Preserve:

- Test execution logs.
- Harbor NOP results.
- Harbor Oracle results.
- Docker build results.
- Failure cases.
- Mutation-test results.
- Execution metrics.
- Documented manual corrections.

# 4. Core Data Flow

The proposed flow between components is:

| Stage | Input | Output |
|---|---|---|
| CLI | User configuration | Factory configuration |
| Repository Manager | Repository path and commit | Verified working copy |
| Repository Adapter | Working copy | Repository profile |
| Baseline Validator | Repository profile | Baseline report |
| Feature Discovery | Repository profile and source evidence | Feature candidates |
| Distinctness Evaluator | Candidate set | Ranked and reviewed candidates |
| Task Generator | Approved candidate | Requirements, patch and tests |
| Package Builder | Task components | Harbor task directory |
| Quality Gates | Generated package | Quality report |
| Harbor Validator | Accepted task package | NOP and Oracle results |
| Evidence Collector | Validation outputs | Final validation report |

# 5. Proposed Module Interfaces

Modules should exchange structured data instead of depending on each other's internal implementation.

The following names and structures are proposed contracts, not existing code.

## Repository Profile

```json
{
  "repository": "pallets/click",
  "base_commit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
  "language": "python",
  "test_runner": "pytest",
  "adapter": "click"
}
```

## Feature Candidate

```json
{
  "candidate_id": "candidate_01",
  "title": "Feature title",
  "real_world_scenario": "Practical software-development context",
  "problem": "Problem being addressed",
  "proposed_behaviour": "Expected new behaviour",
  "acceptance_criteria": [],
  "affected_areas": [],
  "novelty_evidence": [],
  "distinctness_notes": [],
  "status": "pending_review"
}
```

## Quality Report

```json
{
  "task_id": "task_01",
  "structural_validation": "PASS",
  "requirement_validation": "REVIEW",
  "distinctness_validation": "REVIEW",
  "test_validation": "PENDING",
  "harbor_validation": "PENDING",
  "overall_status": "REVIEW",
  "findings": []
}
```

Final schemas will be defined in the implementation and validated consistently across modules.

# 6. Team Responsibilities

The following is the proposed division of ownership. It should be confirmed by the team before implementation.

| Team member | Primary ownership |
|---|---|
| Kanisha — Team Lead | Factory orchestration, repository analysis integration, feature discovery, model integration and task-generation coordination. |
| Devamayookha | Quality Gates, requirements traceability, package-quality evaluation, task-distinctness review and integration coordination. |
| Harshan | Feature-test and regression-test validation, Docker environment, Harbor integration and validation evidence. |

Ownership does not mean isolated development.

All components must follow shared interfaces and undergo integration testing.

# 7. Engineering Principles

1. Repository-independent factory architecture.
2. Repository-specific logic isolated behind adapters.
3. Clean, reproducible starting commits.
4. Independent task generation.
5. Realistic feature-development scenarios.
6. Behaviour-focused requirements.
7. Reference implementations that apply cleanly.
8. Tests that detect missing or incorrect functionality.
9. Existing regression behaviour protected.
10. Meaningful task variation supported by evidence.
11. Automated quality gates.
12. Harbor-compatible validation.
13. Reproducible execution and evidence collection.
14. Secure handling of model credentials.
15. No unsupported claims about automation or novelty.

# 8. Explicit Scope Decisions

For the initial competition prototype:

- Implement the factory in Python.
- Use Click 8.5.1 as the first repository adapter.
- Prioritise command-line execution.
- Generate five distinct tasks.
- Use the repository's own language and pytest environment for generated tasks.
- Use Harbor 0.25.x for task validation.
- Keep model integration behind a configurable interface.
- Do not make a web dashboard a prerequisite.
- Do not introduce additional frameworks unless they solve a demonstrated requirement.

Future repository adapters can be added without redesigning the entire factory, but the initial prototype must first demonstrate reliable operation on the selected repository.

# 9. Definition of Done

The architecture is considered successfully implemented only when:

1. The factory accepts the selected repository and base commit.
2. The baseline is verified.
3. Repository analysis produces useful evidence.
4. Realistic feature candidates are generated.
5. Five substantively different candidates are selected.
6. Each candidate produces a complete task package.
7. Quality Gates assess every package.
8. All five packages have the required Harbor structure.
9. NOP validation produces the expected 0.0 reward.
10. Oracle validation produces the expected 1.0 reward.
11. Feature-removal checks demonstrate test sensitivity.
12. Logs and validation evidence are preserved.
13. The pipeline can be executed again from a clean starting state.
14. The end-to-end demonstration can be reproduced.

---

**Architecture status:** Proposed.

**Next milestone:** Confirm team interfaces and implement the repository-to-task pipeline incrementally.