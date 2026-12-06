<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6C4CE4,EC6B35,0B8F87&height=210&section=header&text=SpecMill&fontSize=72&fontColor=ffffff&fontAlignY=38&desc=From%20Repository%20to%20Verifiable%20Coding%20Tasks&descSize=22&descAlignY=62" alt="SpecMill banner" width="100%"/>

<p>
  <img src="https://img.shields.io/badge/Innodata_AI_Hackathon-2026-6C4CE4?style=for-the-badge" alt="Innodata AI Hackathon 2026">
  <img src="https://img.shields.io/badge/Track_1-Coding_Task_Factory-EC6B35?style=for-the-badge" alt="Track 1 Coding Task Factory">
  <img src="https://img.shields.io/badge/Team-Kalibre-0B8F87?style=for-the-badge" alt="Team Kalibre">
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/pytest-190_passed-0A9EDC?style=flat-square&logo=pytest&logoColor=white" alt="190 tests passed">
  <img src="https://img.shields.io/badge/Harbor_NOP-5%2F5_%E2%86%92_reward_0.0-6F42C1?style=flat-square" alt="Harbor NOP 5/5">
  <img src="https://img.shields.io/badge/Harbor_Oracle-5%2F5_%E2%86%92_reward_1.0-2E8B57?style=flat-square" alt="Harbor Oracle 5/5">
  <img src="https://img.shields.io/badge/Docker-isolated_runs-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/License-MIT-2E8B57?style=flat-square" alt="MIT License">
</p>

### A task is not qualified because a model wrote it.<br/>It is qualified because it survives independent engineering and execution checks.

[**Why SpecMill**](#-why-specmill) ·
[**How it works**](#-how-it-works) ·
[**Architecture**](#-architecture) ·
[**Evidence**](#-validation-evidence) ·
[**Quick start**](#-quick-start) ·
[**Docs**](#-documentation)

</div>

<br/>

> [!NOTE]
> **SpecMill** is a Python-based, model-assisted coding **task factory**. It analyses a pinned open-source repository, discovers feature-development opportunities, generates task specifications, reference patches and tests, and packages everything for **Harbor** validation, so AI coding evaluation becomes reproducible, scalable and evidence-driven.

---

## 🎯 Why SpecMill

Benchmarks for AI coding agents are only as good as their tasks. Hand-written tasks do not scale, and tasks written by a model alone tend to be vague, already implemented upstream, or impossible to verify.

SpecMill closes that gap with a pipeline where **models propose and generate, and deterministic gates decide**.

| | Typical prompt-only task generation | **SpecMill** |
|---|---|---|
| **Grounding** | Generic prompts about a project | Repository-grounded: pinned commit, AST inventory of classes, functions, methods and test references |
| **"Is this feature already there?"** | Model's guess | Isolated runtime API-absence probes against the real baseline |
| **Large source files** | Truncated or dumped into the context | Targeted AST-based source extraction |
| **Tests** | One blended suite | New-feature tests separated from existing regression tests |
| **Regression selection** | Run everything or guess | Static symbol-linked regression selection |
| **Qualification** | "Looks plausible" | Harbor **NOP** and **Oracle** runs with evidence records |
| **Reproducibility** | Depends on the day | Pinned commit, Docker environment, structured evidence |

---

## 📊 At a glance

<div align="center">

| **5** | **5 / 5** | **5 / 5** | **190** | **65 / 44** |
|:---:|:---:|:---:|:---:|:---:|
| Click task packages | Harbor NOP passes<br/>reward `0.0` | Harbor Oracle passes<br/>reward `1.0` | SpecMill tests<br/>passed | Feature / regression<br/>test entries |

</div>

<sub>The five sample packages were each qualified with Harbor individually. See [Current status](#-current-status-and-honest-limits) for exactly what that does and does not claim.</sub>

---

## ⚙️ How it works

Fourteen stages take a pinned repository to qualified task packages. <span title="">🟣 model-assisted</span> stages generate; 🟢 deterministic stages verify; 🟠 Harbor stages qualify.

```mermaid
flowchart TD
    subgraph G1["① Ground"]
        A1["1 · Repository input"] --> A2["2 · Repository verification"] --> A3["3 · Baseline test execution"]
    end
    subgraph G2["② Understand"]
        B1["4 · AST analysis and<br/>capability inventory"]
    end
    subgraph G3["③ Discover"]
        C1["5 · Feature proposal<br/>generation"] --> C2["6 · Structural and<br/>feasibility checks"] --> C3["7 · Runtime absence<br/>verification"] --> C4["8 · Distinctness<br/>screening"]
    end
    subgraph G4["④ Generate"]
        D1["9 · Targeted source<br/>extraction"] --> D2["10 · Reference implementation<br/>and test generation"] --> D3["11 · Regression<br/>selection"]
    end
    subgraph G5["⑤ Qualify"]
        E1["12 · Local validation"] --> E2["13 · Harbor<br/>NOP / Oracle"] --> E3["14 · Qualified task packages<br/>and evidence"]
    end
    G1 --> G2 --> G3 --> G4 --> G5

    classDef det fill:#0B8F87,stroke:#06645f,color:#ffffff;
    classDef llm fill:#6C4CE4,stroke:#4a31b3,color:#ffffff;
    classDef out fill:#EC6B35,stroke:#b34a1c,color:#ffffff;
    class A1,A2,A3,B1,C2,C3,D1,D3,E1 det;
    class C1,C4,D2 llm;
    class E2,E3 out;
```

<details>
<summary><b>Stage reference</b> (what each gate does and what kind of step it is)</summary>

<br/>

| # | Stage | Type | Purpose |
|--:|---|:---:|---|
| 1 | Repository input | 🟢 | Accept the target repository and starting commit |
| 2 | Repository verification | 🟢 | Confirm repository identity, pinned commit and clean working tree |
| 3 | Baseline test execution | 🟢 | Establish which existing tests pass before anything changes |
| 4 | AST analysis and capability inventory | 🟢 | Inventory modules, classes, methods, functions and test references |
| 5 | Feature proposal generation | 🟣 | Propose structured feature candidates from the inventory |
| 6 | Structural and feasibility checks | 🟢 | Reject malformed or unsupported candidates |
| 7 | Runtime absence verification | 🟢 | Probe, in isolation, whether the proposed API already exists |
| 8 | Distinctness screening | 🟣 | Keep the candidate set genuinely different from each other |
| 9 | Targeted source extraction | 🟢 | Pull only the relevant source context via AST |
| 10 | Reference implementation and test generation | 🟣 | Produce the reference patch and feature tests |
| 11 | Regression selection | 🟢 | Select existing tests linked to the touched symbols |
| 12 | Local validation | 🟢 | Check the package locally before spending a Harbor run |
| 13 | Harbor NOP / Oracle | 🟠 | Execution-based qualification |
| 14 | Qualified task packages and evidence | 🟠 | Package plus structured, reproducible evidence records |

</details>

---

## 🧱 Architecture

A modular, provider-independent factory. The Python/Click adapter is the repository adapter currently implemented.

```mermaid
flowchart TB
    subgraph IN["📥 Input layer"]
        direction LR
        i1["Pinned repository"] ~~~ i2["Starting commit"] ~~~ i3["Existing tests"]
    end
    subgraph INT["🔍 Intelligence layer"]
        direction LR
        n1["Python repository adapter"] ~~~ n2["AST analysis"] ~~~ n3["Capability inventory"] ~~~ n4["Test-reference analysis"]
    end
    subgraph MOD["🧠 Model layer"]
        direction LR
        m1["Provider-independent<br/>model interface"] ~~~ m2["Proposal generation"] ~~~ m3["Distinctness screening"] ~~~ m4["Implementation generation"]
    end
    subgraph QC["🛡️ Quality-control layer"]
        direction LR
        q1["Structural checks"] ~~~ q2["Runtime API probes"] ~~~ q3["Regression selection"] ~~~ q4["Local validation"]
    end
    subgraph PKG["📦 Packaging layer"]
        direction LR
        p1["Instructions"] ~~~ p2["Reference patches"] ~~~ p3["Tests"] ~~~ p4["Docker environment"] ~~~ p5["Metadata"]
    end
    subgraph EXE["🚀 Execution layer"]
        direction LR
        e1["Harbor NOP"] ~~~ e2["Harbor Oracle"]
    end
    subgraph OUT["✅ Output"]
        direction LR
        o1["Task packages"] ~~~ o2["Structured reports"] ~~~ o3["Reproducible evidence"]
    end
    IN --> INT --> MOD --> QC --> PKG --> EXE --> OUT

    style IN fill:#0F1016,stroke:#0F1016,color:#ffffff
    style INT fill:#0B8F87,stroke:#06645f,color:#ffffff
    style MOD fill:#6C4CE4,stroke:#4a31b3,color:#ffffff
    style QC fill:#0A9EDC,stroke:#06709a,color:#ffffff
    style PKG fill:#3776AB,stroke:#264f75,color:#ffffff
    style EXE fill:#EC6B35,stroke:#b34a1c,color:#ffffff
    style OUT fill:#2E8B57,stroke:#1d5c39,color:#ffffff
```

**Design principle:** the model layer is allowed to *suggest*. Nothing it produces becomes a task until the quality-control and execution layers accept it.

---

## 📦 Anatomy of a task package

Every candidate that survives the gates is emitted as a self-contained, Harbor-compatible package.

```text
click-feature-task/
├── instruction.md            # the feature specification
├── solution/
│   └── reference.patch       # reference implementation
├── tests/
│   ├── fail_to_pass.json     # new feature tests
│   └── pass_to_pass.json     # existing regression tests
├── environment/
│   └── Dockerfile            # isolated runtime
└── task.toml                 # repository and task metadata
```

### Two states prove a task is real

```mermaid
flowchart LR
    subgraph NOP["NOP · baseline, no solution applied"]
        direction LR
        n1["Feature absent"] --> n2["Feature tests <b>FAIL</b><br/>Regression tests pass"] --> n3["Reward 0.0"]
    end
    subgraph ORA["Oracle · reference patch applied"]
        direction LR
        o1["Reference patch applied"] --> o2["Feature tests <b>PASS</b><br/>Regression tests pass"] --> o3["Reward 1.0"]
    end
    NOP ~~~ ORA
    style NOP fill:#fff3ec,stroke:#EC6B35,color:#0F1016
    style ORA fill:#eef7f1,stroke:#2E8B57,color:#0F1016
    style n3 fill:#EC6B35,stroke:#b34a1c,color:#ffffff
    style o3 fill:#2E8B57,stroke:#1d5c39,color:#ffffff
```

A task that does not fail at baseline has nothing to test. A task that does not pass with the reference patch is unsolvable. SpecMill requires both.

---

## 🧪 Demonstration target: Pallets Click

| | |
|---|---|
| **Project** | [`pallets/click`](https://github.com/pallets/click), Click 8.5.1 |
| **Pinned commit** | [`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`](https://github.com/pallets/click/tree/cf19179e8e2fd54c601378cec9e0d21bb12b6fb1) |
| **Scope** | Primarily `src/click/`; all tasks share the same baseline commit |
| **Test framework** | `pytest` |

Sample packages (each passes NOP and Oracle individually):

| Task | What the feature adds | Feature tests | Regression tests |
|---|---|--:|--:|
| **Choice Aliases** | Configurable aliases for `click.Choice` that resolve to canonical choices | 8 | 7 |
| **Config File Source** | JSON configuration-file support in Click contexts with parameter-source precedence | 19 | 9 |
| **Default Subcommand** | Configurable default-command support for `click.Group` | 12 | 9 |
| **Response File Expansion** | Configurable response-file expansion for commands, including nested files | 21 | 9 |
| **Environment Color Controls** | Environment-based `NO_COLOR` and `FORCE_COLOR` handling with explicit-setting precedence | 5 | 10 |

<sub>Totals across all five are **65 feature-test entries** and **44 regression-test entries**.</sub>

<sub>Pallets Click is an independent project. SpecMill is not affiliated with or endorsed by Pallets.</sub>

---

## ✅ Validation evidence

| Evidence | Result |
|---|---|
| SpecMill test suite | **190 tests passed** (main-branch checkpoint) |
| Feature-test entries across the five samples | **65** |
| Regression-test entries across the five samples | **44** |
| Harbor 0.25.x **NOP** | **5 / 5** passed, aggregate reward **0.0** |
| Harbor 0.25.x **Oracle** | **5 / 5** passed, aggregate reward **1.0** |

Full records: [Sample validation evidence](docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md) · [Implementation and validation report](docs/IMPLEMENTATION_AND_VALIDATION.md)

### 🔎 Current status and honest limits

> [!IMPORTANT]
> We would rather be accurate than impressive.

- The five sample packages passed Harbor **individually**.
- A **single autonomous factory run** that generates *and* qualifies all five has **not yet been achieved**.
- Recent automated pilots were limited by **model API rate limits** and **regression-selection rejections**.
- Model inference relies on available free-tier endpoints, so **availability and quotas constrain throughput**.
- Passing NOP/Oracle shows a package is mechanically sound. It does not by itself prove optimal benchmark difficulty.

---

## 🚀 Quick start

**Prerequisites:** Python 3.10+ (developed on 3.13.5), Git, and Docker with Harbor 0.25.x for execution-based qualification.

```bash
git clone https://github.com/devamayookha/specmill.git
cd specmill

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# macOS / Linux:         source .venv/bin/activate

python -m pytest          # run the SpecMill test suite
```

For the full generation and qualification workflow, follow the [**Demo Runbook**](docs/DEMO_RUNBOOK.md). Model-provider credentials are supplied through your own environment and are never stored in the repository.

---

## 🧰 Tech stack

| Area | Technology |
|---|---|
| **Language and analysis** | Python, Python `ast` |
| **Testing** | pytest |
| **Versioning** | Git |
| **Isolation and qualification** | Docker, Harbor 0.25.x |
| **Model providers** | OpenAI-compatible API, Google Gemini API, OpenRouter (free-model endpoint) behind one provider-independent interface |
| **Evidence** | JSON-based evidence and generation records |

---

## 📚 Documentation

| Document | What it covers |
|---|---|
| [Demo Runbook](docs/DEMO_RUNBOOK.md) | Step-by-step walkthrough of analysis, discovery, generation and validation |
| [Implementation and Validation](docs/IMPLEMENTATION_AND_VALIDATION.md) | How the pipeline is built and how it was verified |
| [Sample Validation Evidence](docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md) | NOP and Oracle results for the sample packages |

---

## 🗺️ Roadmap

- [x] Python repository adapter and AST capability inventory
- [x] Feature proposal, structural, absence and distinctness gates
- [x] Reference patch and feature-test generation with symbol-linked regression selection
- [x] Harbor-compatible packaging with NOP/Oracle qualification evidence
- [x] Five individually qualified Click task packages
- [ ] One autonomous run that generates and qualifies all five
- [ ] More resilient handling of provider rate limits and regression-selection rejections
- [ ] Declarative behavioural probe verifier (in review)
- [ ] Adapters for additional languages and repositories

---

## 👥 Team Kalibre

**Innodata AI Hackathon 2026 · Track 1 — Coding Task Factory**

| Member | GitHub |
|---|---|
| Kanisha M | [@kanisha0729](https://github.com/kanisha0729) |
| B R Devamayookha | [@devamayookha](https://github.com/devamayookha) |
| Harshan S | [@HARSHAN-S1802](https://github.com/HARSHAN-S1802) |

---

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=6C4CE4,EC6B35,0B8F87&height=110&section=footer" alt="" width="100%"/>

**SpecMill** · From Repository to Verifiable Coding Tasks

</div>
