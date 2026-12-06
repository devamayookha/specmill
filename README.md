# SpecMill — AI Coding Task Factory

**Innodata AI Hackathon 2026 · Track 1: Coding Task Factory**

SpecMill is a Python-based, model-assisted pipeline that analyses a pinned open-source repository, proposes feature-development tasks, generates reference implementations and feature tests, selects existing regression tests, packages tasks for Harbor, and records qualification evidence.

The current demonstration target is **Click 8.5.1**, pinned to commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

> **Scope:** The implemented repository adapter is Python-specific and the pipeline is currently preflighted for Click. This repository does not claim language-agnostic repository support.

## What the factory produces

A generated task package contains:

```text
task-name/
├── instruction.md
├── solution/
│   ├── reference.patch
│   └── solve.sh
├── tests/
│   ├── fail_to_pass.json
│   ├── pass_to_pass.json
│   ├── run_tests.py
│   └── feature and regression test files
├── environment/
│   └── Dockerfile
└── task.toml
```

Every task starts from the same pinned Click commit. Feature tests and existing regression tests are maintained separately.

## Five qualified sample packages

The committed sample package set has been validated individually with Harbor 0.25.0.

| Sample | Feature tests | Regression tests | NOP | Oracle |
|---|---:|---:|---|---|
| Choice aliases | 8 | 7 | PASS · 0.0 | PASS · 1.0 |
| JSON configuration-file source | 19 | 9 | PASS · 0.0 | PASS · 1.0 |
| Configurable default subcommand | 12 | 9 | PASS · 0.0 | PASS · 1.0 |
| Environment colour controls | 5 | 10 | PASS · 0.0 | PASS · 1.0 |
| Response-file expansion | 21 | 9 | PASS · 0.0 | PASS · 1.0 |
| **Total** | **65** | **44** | **5/5** | **5/5** |

The machine-readable index and per-task Harbor reports are under `docs/validation/evidence/2026-12-06/`. These results validate the five prepared sample packages. **They do not, by themselves, prove that one autonomous factory execution generated all five.** A completed end-to-end run must be demonstrated by a retained `pipeline-summary.json` with `target_met: true` and five qualified task records.

## Architecture

The factory stages are:

1. Verify repository URL, clean working tree and pinned base commit.
2. Run the original repository test suite as a baseline.
3. Analyse Python modules, classes, functions and public API information.
4. Build a symbol inventory and static implementation-to-test references.
5. Generate candidate feature specifications using a configured model provider.
6. Apply deterministic structural checks and model-assisted distinctness screening.
7. Verify narrowly defined API gaps with allowlisted isolated runtime probes: constructor keywords, method/callable signature parameters, and one fixed Click ProgressBar format token.
8. Generate a reference patch and feature tests from bounded source context.
9. Select existing regression tests using static symbol-reference evidence.
10. Validate locally, assemble a Harbor task, and run NOP and Oracle.
11. Record candidate outcomes, task artifacts and qualification evidence.

The pipeline records that runtime probes establish only the tested constructor/signature/formatter-token gap—not broader behavioural novelty. The ProgressBar token probe is restricted to one hard-coded Click handler; no model-authored Python or shell code is executed. Model-assisted distinctness is not proof, and static test references do not prove coverage.

See [Implementation and Validation](docs/IMPLEMENTATION_AND_VALIDATION.md) for module responsibilities, current scope, evidence and limitations. The earlier architecture and contract documents remain useful design history; the implementation note describes what is actually implemented.

## Quick start

### 1. Prerequisites

- Python 3.10 or later
- Git
- Docker Desktop / Docker Engine
- Harbor 0.25.x
- A supported model provider configured through environment variables

### 2. Install SpecMill

Run in PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip install "harbor==0.25.*"
```

Check the tools:

```powershell
python --version
specmill --version
harbor --version
docker info
```

### 3. Configure a model provider

For an OpenAI-compatible endpoint:

```powershell
$env:SPECMILL_PROVIDER = "openai-compatible"
$env:SPECMILL_PROVIDER_NAME = "google-gemini-api"
$env:SPECMILL_API_BASE_URL = "<provider-chat-completions-base-url>"
$env:SPECMILL_MODEL = "<model-identifier>"
$env:SPECMILL_API_KEY = "<secret>"
```

For the Gemini OpenAI-compatible interface, use the provider's documented base URL and an enabled model identifier. Keep the key in the shell environment; never commit it or include it in screenshots or evidence.

The provider layer also supports an authenticated Claude Code CLI:

```powershell
$env:SPECMILL_PROVIDER = "claude-code"
$env:SPECMILL_MODEL = "<optional-model-override>"
```

The pipeline records the provider and model reported by the selected provider object. Preserve that run summary for disclosure.

### 4. Prepare an independent Click checkout

Do not run the factory against a repository containing a generated feature patch or local test modifications.

```powershell
$clickPath = Join-Path $env:USERPROFILE "click-factory-input"
git clone https://github.com/pallets/click.git $clickPath
git -C $clickPath fetch --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C $clickPath checkout --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C $clickPath rev-parse HEAD
git -C $clickPath status --short
```

The SHA must equal the pinned commit and the working tree must be clean.

### 5. Run the factory

Use an output directory outside both repositories:

```powershell
$outputPath = Join-Path $env:USERPROFILE "specmill-factory-output"

specmill factory `
  --repo $clickPath `
  --base-commit "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1" `
  --expected-remote "https://github.com/pallets/click.git" `
  --output $outputPath `
  --target-count 5 `
  --candidate-count 15 `
  --timeout-seconds 1800 `
  --harbor-timeout-seconds 1800
```

An executable exit code alone is not enough. Inspect:

```powershell
Get-Content (Join-Path $outputPath "pipeline-summary.json") -Raw
```

A successful five-task run must report `"target_met": true`, `"qualified_task_count": 5`, and five qualified task records. An incomplete run is still useful evidence, but it must be reported as incomplete.

For a guarded setup-and-run script and a walkthrough sequence, see [Demo Runbook](docs/DEMO_RUNBOOK.md) and `scripts/run_factory_demo.ps1`.

## Tests

```powershell
python -m pytest -q
```

The repository CI workflow runs the suite on Python 3.10 and 3.13 after it is merged to the shared branch.

## Validation interpretation

- **NOP:** unmodified baseline; feature tests are expected to fail while regression tests pass. Expected reward: `0.0`.
- **Oracle:** reference patch applied; feature and regression tests pass. Expected reward: `1.0`.
- **Mutation check:** deliberately remove or revert the feature and confirm the feature tests fail again.

Inspect per-task reports, test counts, process errors and exceptions. A reward number without the underlying test and environment evidence is not sufficient.

## Limitations

- Only the Python/Click adapter is implemented and demonstrated.
- Runtime probes support constructor-keyword rejection, exact method/function signature inspection, and one allowlisted Click ProgressBar format-token check. These are narrow API-surface checks, not proof that a feature's wider behaviour is absent. Methods/functions with `**kwargs`, timeouts, wrong-source results, and errors are inconclusive or rejected.
- Semantic distinctness is model-assisted and requires human review.
- Regression selection uses static references as relevance evidence, not as proof of test coverage.
- The five sample packages are individually Harbor-validated; end-to-end autonomous generation is a separate claim and requires a successful retained factory run.

## Key files

- `src/specmill/factory_pipeline.py` — pipeline orchestration
- `src/specmill/cli.py` — CLI entry point
- `src/specmill/adapters/python.py` — Python repository adapter
- `src/specmill/capabilities.py` — capability and test-reference analysis
- `src/specmill/proposal_generation.py` — feature proposal prompt and validation
- `src/specmill/absence_verification.py` — allowlisted isolated runtime API probes
- `src/specmill/task_generation.py` — reference patch and feature-test generation
- `src/specmill/task_packager.py` — Harbor package builder
- `src/specmill/harbor_validation.py` — Harbor NOP/Oracle qualification
- `docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md` — sample portfolio summary

**Repository:** https://github.com/devamayookha/specmill
