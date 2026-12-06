<div align="center">

# ⚙️ SpecMill
### From open-source repositories to reproducible coding tasks.

<p>
  <img src="https://img.shields.io/badge/Innodata_AI_Hackathon-2026-6C4CE4?style=for-the-badge" alt="Innodata AI Hackathon 2026">
  <img src="https://img.shields.io/badge/Track-01%20%7C%20Coding%20Task%20Factory-EC6B35?style=for-the-badge" alt="Track 1 Coding Task Factory">
  <img src="https://img.shields.io/badge/Team-Kalibre-0B8F87?style=for-the-badge" alt="Team Kalibre">
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Harbor-0.25.x-6F42C1?style=flat-square" alt="Harbor 0.25.x">
  <img src="https://img.shields.io/badge/Execution-Docker-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/Tests-pytest-0A9EDC?style=flat-square" alt="pytest">
  <img src="https://img.shields.io/badge/License-MIT-2E8B57?style=flat-square" alt="MIT License">
</p>

**A model-assisted task-generation pipeline that analyses a pinned software repository, proposes feature-development work, creates reference patches and tests, and packages candidates for Harbor validation.**

[Repository](https://github.com/devamayookha/specmill) · [Demo Runbook](docs/DEMO_RUNBOOK.md) · [Implementation & Validation](docs/IMPLEMENTATION_AND_VALIDATION.md) · [Sample Validation Evidence](docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md)

</div>

---

## 👥 Team Kalibre

**Competition:** Innodata AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory

**Team members:**

- Kanisha M
- B R Devamayookha
- Harshan S

---

## 💡 What is SpecMill?

Turning an existing software repository into useful coding tasks takes more than asking an AI model to invent feature ideas. A task must be grounded in the real codebase, be implementable, include tests that detect the missing feature, preserve existing behaviour, and run in a reproducible environment.

**SpecMill is being built to automate that workflow.** It takes a repository at a known commit and moves through repository verification, source and test analysis, feature-candidate generation, validation gates, reference implementation and test generation, task packaging, and Harbor qualification.

> **Demonstration target:** [`pallets/click`](https://github.com/pallets/click), Click **8.5.1**, pinned to commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.

## 🧭 How the factory works

```mermaid
flowchart TD
    A[Open-source repository + pinned commit] --> B[Verify remote, SHA and clean tree]
    B --> C[Run baseline tests]
    C --> D[Analyse Python modules and symbols]
    D --> E[Build capability and test-reference indexes]
    E --> F[Generate feature candidates]
    F --> G[Structural checks + distinctness screening]
    G --> H[Allowlisted runtime absence probes]
    H --> I[Extract bounded source context]
    I --> J[Generate reference patch + feature tests]
    J --> K[Select regression tests]
    K --> L[Local NOP / Oracle checks]
    L --> M[Package task for Harbor]
    M --> N[Harbor qualification + evidence]
```

### 🔍 Engineering gates

| Gate | Why it exists |
|---|---|
| Repository integrity | Confirms the expected remote, pinned commit and clean working tree. |
| Baseline tests | Records the behaviour of the unmodified repository. |
| Repository-grounded proposals | Constrains candidates to discovered modules and indexed symbols. |
| Absence verification | Uses allowlisted, isolated checks for supported API gaps. |
| Source-context control | Supplies relevant bounded source excerpts instead of oversized whole modules. |
| Regression selection | Uses direct symbol-reference evidence and fails closed when evidence is insufficient. |
| Local + Harbor validation | Tests both the unmodified baseline and the reference implementation. |

## 📦 What a task package contains

Each task is structured for repeatable execution rather than being only a prompt or feature description.

```text
task-name/
├── instruction.md              # Feature requirements for the task solver
├── solution/
│   ├── reference.patch         # Reference implementation
│   └── solve.sh
├── tests/
│   ├── fail_to_pass.json      # New feature tests
│   ├── pass_to_pass.json      # Existing regression tests
│   ├── run_tests.py
│   └── test_*.py
├── environment/
│   └── Dockerfile
└── task.toml                  # Harbor task metadata
```

## ✅ Sample task validation

Five prepared sample packages have been individually validated with **Harbor 0.25.0** against the pinned Click baseline.

| Sample package | Feature tests | Regression tests | NOP | Oracle |
|---|---:|---:|---:|---:|
| Choice aliases | 8 | 7 | ✅ PASS · 0.0 | ✅ PASS · 1.0 |
| JSON configuration-file source | 19 | 9 | ✅ PASS · 0.0 | ✅ PASS · 1.0 |
| Configurable default subcommand | 12 | 9 | ✅ PASS · 0.0 | ✅ PASS · 1.0 |
| Environment colour controls | 5 | 10 | ✅ PASS · 0.0 | ✅ PASS · 1.0 |
| Response-file expansion | 21 | 9 | ✅ PASS · 0.0 | ✅ PASS · 1.0 |
| **Total** | **65** | **44** | **5/5 passed** | **5/5 passed** |

### Understanding the two Harbor modes

- **NOP — no patch:** the original repository is tested. Feature tests should fail while existing regression tests pass. Expected reward: `0.0`.
- **Oracle — reference patch applied:** feature tests and regression tests should pass. Expected reward: `1.0`.

Detailed reports and the machine-readable evidence index are available in [`docs/validation/evidence/2026-12-06/`](docs/validation/evidence/2026-12-06/).

> ⚠️ **Evidence boundary:** these results validate five prepared sample packages individually. They do **not** establish that one autonomous SpecMill execution generated all five. That stronger claim requires a retained `pipeline-summary.json` showing `target_met: true` and five qualified task records. Do not interpret the sample-package results as proof of that run.

## 🧰 Technology

- **Python** — CLI and pipeline implementation
- **Python AST** — repository and symbol analysis
- **pytest** — automated tests
- **Git** — pinned source baseline and patch handling
- **Docker** — isolated task execution
- **Harbor 0.25.x** — task qualification
- **Model provider interface** — supports Claude Code CLI and OpenAI-compatible chat-completions providers

## 🚀 Quick start

### Prerequisites

- Python 3.10 or later
- Git
- Docker Desktop or Docker Engine
- Harbor 0.25.x
- A supported model provider configured through environment variables

### 1. Clone and install SpecMill

```powershell
git clone https://github.com/devamayookha/specmill.git
cd specmill

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip install "harbor==0.25.*"
```

### 2. Configure a provider

For an OpenAI-compatible provider, set the endpoint, provider name, model and API key in the shell environment:

```powershell
$env:SPECMILL_PROVIDER = "openai-compatible"
$env:SPECMILL_PROVIDER_NAME = "<provider-name>"
$env:SPECMILL_API_BASE_URL = "<chat-completions-base-url>"
$env:SPECMILL_MODEL = "<model-id>"
$env:SPECMILL_API_KEY = "<secret>"
```

Or use an authenticated Claude Code CLI:

```powershell
$env:SPECMILL_PROVIDER = "claude-code"
$env:SPECMILL_MODEL = "<optional-model-override>"
```

**Never commit API keys or expose them in screenshots or recordings.**

### 3. Prepare the pinned Click checkout

Keep the target repository separate from the SpecMill repository and from generated task output.

```powershell
$clickPath = Join-Path $env:USERPROFILE "click-factory-input"
git clone https://github.com/pallets/click.git $clickPath
git -C $clickPath fetch --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C $clickPath checkout --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
git -C $clickPath rev-parse HEAD
git -C $clickPath status --short
```

Confirm that `HEAD` equals the pinned SHA and that the working tree is clean.

### 4. Run the factory

Use a new output directory outside both repositories:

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

Inspect the result:

```powershell
Get-Content (Join-Path $outputPath "pipeline-summary.json") -Raw
```

A successful five-task run must explicitly report `target_met: true`, `target_task_count: 5`, at least five qualified tasks, and five retained qualified-task records. An incomplete run must be reported as incomplete.

## 🧪 Run the tests

```powershell
python -m pytest -q
```

The repository CI workflow is configured for Python 3.10 and 3.13.

## 🧱 Current scope and limitations

- The implemented and demonstrated repository adapter is **Python-specific**, and the current demonstration target is Click. This is not yet a language-agnostic factory.
- Runtime absence probes cover allowlisted constructor-keyword, method-signature, callable-signature and one fixed Click ProgressBar format-token check. These establish narrow API-surface gaps, not broad behavioural novelty.
- Model-assisted distinctness screening requires human review.
- Static symbol references help select regression tests but do not prove test coverage.
- Model-generated proposals and patches are untrusted until they pass validation gates.
- The prepared sample packages' Harbor results and a successful autonomous five-task run are separate claims; retain and report the actual pipeline summary.

## 📚 Project documentation

| Document | Purpose |
|---|---|
| [Demo Runbook](docs/DEMO_RUNBOOK.md) | Reproducible walkthrough and recording checklist |
| [Implementation & Validation](docs/IMPLEMENTATION_AND_VALIDATION.md) | Implemented modules, evidence and limitations |
| [Architecture](docs/architecture.md) | System architecture |
| [Module Contracts](docs/module-contracts.md) | Responsibilities and interfaces |
| [Organizer Intent & Judging](docs/organizer-intent-and-judging.md) | Interpreted problem requirements and judging priorities |
| [Requirements Traceability](docs/requirements-traceability.md) | Requirement-to-implementation/evidence mapping |
| [Sample Harbor Validation](docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md) | Summary of the five sample package reports |

---

<div align="center">

### Team Kalibre · Innodata AI Hackathon 2026

[⬆ Back to top](#-specmill)

</div>
