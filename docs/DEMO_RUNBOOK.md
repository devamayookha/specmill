# SpecMill — End-to-End Demo Runbook

## Goal of the demonstration

Show the factory operating against a clean, pinned Click checkout and then inspect the resulting evidence. Do not present the five existing sample packages as a successful autonomous run unless the current run's `pipeline-summary.json` proves that it met the five-task target.

## Pre-demo checklist

- Python 3.10+ is available.
- SpecMill is installed in its virtual environment.
- Git is available.
- Docker is running.
- Harbor 0.25.x is installed.
- The selected model provider is configured in environment variables.
- The API key is not visible in the terminal recording.
- The Click input checkout is clean and pinned to the expected commit.
- The output directory is new or empty.

The guarded PowerShell helper is `scripts/run_factory_demo.ps1`.

## Walkthrough sequence

### 1. Introduce the task factory

Show the SpecMill repository and explain that it analyses a pinned repository, generates new feature-development tasks, packages them for Harbor and validates both the baseline and reference implementation.

### 2. Show the target baseline

Show the Click remote and pinned commit:

```text
https://github.com/pallets/click
cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

Show that the working tree is clean before starting the pipeline.

### 3. Show the CLI and configured provider

Run:

```powershell
specmill --help
specmill factory --help
```

Show only non-secret provider/model configuration. Never print `SPECMILL_API_KEY`.

### 4. Run the pipeline

Use the script or the exact command from the README. Keep the factory output directory outside both the SpecMill and Click repositories.

### 5. Inspect generation and qualification

Show the generated output directory and `pipeline-summary.json`. Explain candidate statuses, rejection stages, number of generated proposals, number of absence-verified candidates, qualified-task count and `target_met`.

Open one generated task package and inspect:

- `instruction.md`
- `solution/reference.patch`
- `tests/fail_to_pass.json`
- `tests/pass_to_pass.json`
- `environment/Dockerfile`
- `task.toml`

### 6. Explain NOP and Oracle

Show the Harbor validation report for one generated task.

- NOP must pass regression tests, fail feature tests, and yield reward 0.0.
- Oracle must pass both sets of tests and yield reward 1.0.

The prepared sample package evidence can be shown from `docs/validation/evidence/2026-12-06/`, but label it as the package-level sample validation record.

### 7. Close with limitations

Be explicit:

- The implemented adapter is Python/Click.
- Runtime probes cover only specific constructor, method/function signature or allowlisted formatter-token gaps; they do not prove broader behavioural novelty.
- Model-assisted distinctness screening requires human review.
- Static symbol references do not prove regression coverage.
- Existing sample package validation and an autonomous five-task factory run are separate pieces of evidence.

## What counts as a successful end-to-end factory run

All of the following must be true:

1. The process creates `pipeline-summary.json`.
2. `target_met` is `true`.
3. `target_task_count` is 5.
4. `qualified_task_count` is at least 5.
5. There are five entries under `qualified_tasks`.
6. Each package has a retained Harbor report with `qualified: true`.
7. The run records the repository SHA and actual model provider/model.
8. The output artifacts are retained and are reproducible from the pinned baseline.

If any condition fails, report the actual outcome and show the rejection evidence rather than implying completion.

## Suggested recording checklist

- [ ] CLI and repository identity
- [ ] Pinned Click base commit and clean state
- [ ] Provider and model shown without secrets
- [ ] Pipeline execution
- [ ] Candidate evaluation and screening
- [ ] Generated task package anatomy
- [ ] NOP and Oracle evidence
- [ ] Final pipeline summary
- [ ] Limitations and scope stated accurately
