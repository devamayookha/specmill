# SpecMill — Implementation and Validation

**Competition:** Innodata AI Hackathon 2026  
**Track:** 1 — Coding Task Factory  
**Target repository:** `pallets/click` · Click 8.5.1  
**Pinned baseline:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`  
**Task framework:** Harbor 0.25.x · Harbor 0.25.0 recorded for sample validation  
**Execution environment:** Docker  
**Test runner:** pytest

## 1. What is implemented

SpecMill is a Python CLI application and model-assisted task-generation pipeline. It verifies a target repository, builds source and test evidence, proposes feature tasks, generates candidate implementations, packages tasks and qualifies them with Harbor.

The only implemented and demonstrated repository adapter is Python. The factory is preflighted for the approved Click repository; support for additional languages and repositories remains future work.

The repository also contains five sample Harbor task packages. Their package-level NOP/Oracle validation is documented separately from the success criteria for one end-to-end factory run.

## 2. Pipeline stages

| Stage | Work performed | Main implementation |
|---|---|---|
| Repository verification | Check remote, pinned SHA and clean working tree | `repository.py` |
| Baseline | Run original tests and preserve result | `baseline.py` |
| Repository analysis | Inspect Python source modules and API symbols | `adapters/python.py` |
| Capability analysis | Build symbol inventory and static test-reference links | `capabilities.py` |
| Discovery context | Prepare bounded source/test evidence for candidate generation | `feature_discovery.py` |
| Proposal generation | Ask configured provider for feature candidates; validate schema and repository references | `proposal_generation.py` |
| Candidate evaluation | Deterministic structure checks; model-assisted semantic overlap review | `feature_discovery.py`, `factory_pipeline.py` |
| Runtime absence probe | Run allowlisted constructor-keyword, method-signature, callable-signature and fixed ProgressBar format-token checks in an isolated process | `absence_verification.py` |
| Source context | Resolve approved affected modules and constrain prompt context | `factory_pipeline.py` |
| Regression selection | Select test references using static symbol evidence | `regression_selection.py` |
| Implementation generation | Generate a unified reference patch and feature tests | `task_generation.py` |
| Local test validation | Check NOP and patched implementation locally | `task_validation.py` |
| Harbor package | Create task instructions, patch, manifests, Dockerfile and metadata | `task_packager.py` |
| Harbor qualification | Run NOP and Oracle, retain structured results | `harbor_validation.py` |

The main orchestrator is `src/specmill/factory_pipeline.py`. The executable command is `specmill factory`.

## 3. Task package anatomy

Each generated package uses this structure:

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
│   ├── Dockerfile
│   └── test modules and support files
├── environment/
│   └── Dockerfile
└── task.toml
```

`fail_to_pass.json` lists feature tests expected to fail on the unmodified baseline and pass after the reference patch. `pass_to_pass.json` lists existing regression tests expected to pass in both modes.

## 4. Sample portfolio

All five sample packages target the same pinned Click baseline.

| Package | Feature | Feature tests | Regression tests |
|---|---|---:|---:|
| `click-choice-aliases-rebuilt` | Additional aliases for `click.Choice` values | 8 | 7 |
| `click-config-file-source` | JSON configuration-file value source and precedence | 19 | 9 |
| `click-default-subcommand` | Configurable default group subcommand | 12 | 9 |
| `click-environment-color-controls` | `NO_COLOR` and `FORCE_COLOR` environment controls | 5 | 10 |
| `click-response-file-expansion` | Response-file token expansion and command integration | 21 | 9 |
| **Total** | | **65** | **44** |

## 5. Recorded Harbor validation of sample packages

The committed evidence index records five packages, all individually qualified with Harbor 0.25.0:

- NOP: 5/5 PASS, reward 0.0.
- Oracle: 5/5 PASS, reward 1.0.
- Feature-test entries: 65.
- Regression-test entries: 44.
- Per-task reports and report hashes: `docs/validation/evidence/2026-12-06/`.

The summary is in `docs/validation/SAMPLE-TASKS-HARBOR-VALIDATION.md`; the machine-readable evidence index is `docs/validation/evidence/2026-12-06/submission-evidence-index.json`.

This evidence establishes the validity of the five prepared sample task packages. It does **not** establish that one invocation of the current autonomous factory generated all five packages. That claim requires a separate factory output directory containing `pipeline-summary.json` with `target_met: true` and five qualified records.

## 6. NOP, Oracle and mutation semantics

| Gate | Starting state | Expected result |
|---|---|---|
| NOP | Original Click baseline, no feature patch | All regression tests pass; feature tests fail; reward 0.0 |
| Oracle | Reference patch applied | All regression and feature tests pass; reward 1.0 |
| Mutation | Remove or revert the feature behaviour | Feature tests fail again |

Harbor's qualification report includes the NOP and Oracle mode statuses and rewards. Preserve the complete report, not only a manually copied reward value.

## 7. Model and tool configuration

The provider interface supports:

- Claude Code CLI, selected with `SPECMILL_PROVIDER=claude-code`.
- An OpenAI-compatible chat-completions endpoint, selected with `SPECMILL_PROVIDER=openai-compatible`.

The configured provider name and model are written into the pipeline summary from the actual provider object. The run summary is the source of truth for the final execution's model disclosure. API credentials are loaded through environment variables and must not be committed.

The provider-agnostic architecture allows model providers to change without replacing the pipeline stages. Model-generated proposals and code remain untrusted inputs until they pass structural, local-test and Harbor checks.

## 8. Engineering controls and current boundaries

**Repository integrity.** The factory checks the selected repository and baseline before running its generation flow. Every sample task records the same full Click commit.

**Task isolation.** Each task package is built from the baseline and has its own feature tests, regression manifest, solution patch and environment.

**Test separation.** Feature and regression tests are stored in separate manifests and executed separately by the task runner.

**Generation constraints.** Candidate references are checked against complete class, method and function indexes while compact source context remains bounded. Runtime probes use a small allowlist and an isolated interpreter; arbitrary model-generated code is never executed. Generated patches and test node IDs are validated before package assembly.

**Harbor gate.** Only a task that passes both NOP and Oracle qualification is counted as qualified by the factory.

### Limitations

1. **Adapter coverage:** Python/Click is the only implemented and demonstrated adapter.
2. **API-gap verification:** the absence verifier supports constructor keywords, exact method/function signature parameters, and one allowlisted Click ProgressBar format token. Signature probes treat `**kwargs` as inconclusive; malformed targets, wrong-source imports, timeouts and runtime errors do not qualify. These checks establish only a narrow API surface gap, not broader behavioural novelty.
3. **Semantic distinctness:** model-assisted review is a useful screening step but is not a proof. Human review is still required.
4. **Regression relevance:** static symbol references guide selection but do not prove coverage or behavioural relevance. Candidate-specific regression selection needs further improvement.
5. **Model variability:** proposal and implementation results depend on the configured model and prompt. Retain actual run outputs and model metadata.
6. **End-to-end demonstration:** a prepared and individually validated task is not evidence of autonomous generation. Report the factory's actual `target_met` value.

## 9. Reproducibility

Target repository: https://github.com/pallets/click  
SpecMill repository: https://github.com/devamayookha/specmill  
Base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

The exact SpecMill commit, provider name and model identifier should be captured alongside each final run. The API key must never be included.
