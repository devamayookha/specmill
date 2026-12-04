# SpecMill architecture (draft v0.1)

Status: **draft for team review.** Items marked *(verify)* are assumptions to
confirm against the Hack2skill dashboard or the Harbor docs. Items marked
*(proposal)* are open for the team to change.

## 1. Goal

SpecMill is a reusable pipeline that takes an existing open-source repository
(first target: **Click 8.5.1 at commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`**)
and produces **five distinct, validated feature-development tasks** in Harbor
format. The deliverable is the pipeline, not five hand-written tasks.

Each task package contains:

- `instruction.md` - clear feature requirements
- a working reference implementation (the "oracle" solution)
- feature tests and regression tests
- environment and metadata (Dockerfile, `task.toml`)

Validation uses Harbor: the oracle must pass, a do-nothing baseline must fail,
and existing behaviour must not regress.

## 2. Pipeline overview

```mermaid
flowchart TD
    R[Click repo @ pinned commit] --> S0[0 analyze]
    S0 --> A[repo_analysis.json]
    A --> S1[1 specgen]
    B[feature briefs from team audit] --> S1
    S1 --> SP[specs/ID.json]
    SP --> G1{gates G1-G2}
    G1 --> S2[2 instruction]
    G1 --> S3[3 solution]
    G1 --> S4[4 tests]
    S2 --> S5[5 package]
    S3 --> S5
    S4 --> S5
    S5 --> T[tasks/ID/ Harbor folder]
    T --> S6[6 validate with Harbor]
    S6 --> E[evidence/ID/]
    E --> S7[7 report]
    S7 --> SUM[evidence/summary.md]
```

Every stage reads and writes **files** (the contracts in section 4). That lets
three people build stages in parallel and lets any stage be re-run on its own.

## 3. Stages, owners and status

Owners follow the split Deva proposed; items marked *(proposal)* were not
explicitly assigned.

| # | Stage | Input | Output | Owner | Status |
|---|---|---|---|---|---|
| 0 | analyze | repo path | `repo_analysis.json/.md` | Kanisha | done (PR #1) |
| 1 | specgen | analysis + feature brief | `specs/<id>.json` | Deva | todo |
| 2 | instruction | spec | `instruction.md` | Deva | todo |
| 3 | solution | spec + repo | `solution/patch.diff`, `solve.sh` | Kanisha | todo |
| 4 | tests | spec + repo | `tests/` feature and regression tests | Harshan | todo |
| 5 | package | stages 2-4 | `tasks/<id>/` Harbor folder | Kanisha *(proposal)* | todo |
| 6 | validate | task folder | logs + `results.json` | Harshan | todo |
| 7 | report | all results | `evidence/summary.md` | Harshan + Deva *(proposal)* | todo |
| - | orchestrator CLI | all stages | one command runs everything | Kanisha | todo |

## 4. Data contracts

### 4.1 Feature spec: `specs/<id>.json`

```json
{
  "id": "F1-short-name",
  "title": "One-line feature title",
  "summary": "2-4 sentences: what the user can do after this feature exists.",
  "primary_files": ["src/click/<module>.py"],
  "also_touches": [],
  "public_api": [
    {"module": "click", "name": "<name>", "kind": "function|class|option|flag",
     "signature": "exact signature or CLI usage"}
  ],
  "acceptance_criteria": [
    {"id": "AC1", "text": "Given ..., when ..., then ... (observable, testable)"}
  ],
  "edge_cases": ["..."],
  "non_goals": ["..."],
  "regression_scope": ["tests/test_<area>.py"],
  "novelty_check": {
    "existing_api_searched": ["git grep -n -i '<term>' -- src/click"],
    "extensions_checked": ["<package>: <what it does / does not do>"]
  }
}
```

Rules: every name a test will import must appear in `public_api`; every
acceptance criterion must be checkable by a test without guessing a name.

### 4.2 Harbor task folder: `tasks/<id>/` *(verify against installed Harbor version)*

```
task.toml              metadata, timeouts, resources
instruction.md         the feature requirements shown to the agent
environment/Dockerfile Click pinned to the verified commit + pytest
solution/solve.sh      applies the reference patch (the oracle)
tests/test.sh          runs feature + regression tests, writes reward to
                       /logs/verifier/reward.txt
```

### 4.3 Evidence: `evidence/<id>/`

`baseline.log`, `oracle.log`, `noop.log`, `stability.json` (repeat runs),
`results.json` (gate-by-gate pass/fail), plus LLM call records (section 6).

## 5. Quality gates (what "valid and distinct" means)

Area diversity from the analyzer only spreads where we explore. **Behavioural
distinctness is checked here, at feature level.**

| Gate | Check | Where |
|---|---|---|
| G1 | spec passes schema; every criterion has an id; `novelty_check` filled in | specgen |
| G2 | **distinctness across specs:** different primary file or different public API names; acceptance-criteria overlap below a threshold *(proposal: 0.4 word-set overlap)* | specgen |
| G3 | **no underspecification:** every new name imported by tests appears in `instruction.md`; instruction contains no solution code | package |
| G4 | **baseline:** feature tests FAIL and regression tests PASS on unmodified Click | validate |
| G5 | **oracle:** all tests PASS with the reference patch applied | validate |
| G6 | **stability:** oracle run 3 times gives identical results | validate |
| G7 | **no-op agent fails** in Harbor | validate |
| G8 | **pipeline repeatability:** re-running from the same specs and recorded LLM outputs gives byte-identical task folders | orchestrator |

A task counts as **done** only when G1-G8 pass and the evidence is committed.

## 6. LLM use and repeatability *(proposal)*

LLM calls are allowed in stages 1, 2 (polish only), 3 and 4. To keep the pipeline
repeatable and auditable:

- all calls go through one wrapper (`llm.py`) that records model, parameters,
  prompt and response under `evidence/<id>/llm_calls/`;
- a **replay mode** reuses recorded responses by prompt hash, so a re-run needs
  no model access and produces identical output (this is what G8 tests);
- stage 3 runs a bounded repair loop (max 3 attempts): generate patch, run
  tests, feed failures back, stop on pass or on the attempt limit.

Model access is **not confirmed yet** (organiser credentials not received).

## 7. Build order (vertical slice first)

Time is short (submission target Dec 5, official deadline Dec 6, 11:55 PM IST),
so build **one task end to end before widening**.

1. **Tonight:** lock the final five features (Deva leads; use section 4.1 and the
   `novelty_check` fields). Harshan confirms Docker and Harbor run a trivial task
   on Click with the oracle passing. Kanisha writes the spec schema check and the
   orchestrator skeleton.
2. **Dec 5 morning:** push feature F1 through stages 1-7 and Harbor validation.
   Fix the contracts where reality disagrees with this document.
3. **Dec 5 afternoon:** run F2-F5 through the same pipeline; collect evidence.
4. **Dec 5 evening:** PPT, demo video, submit.
5. **Dec 6:** buffer only.

## 8. Fallback if model access never arrives *(decision for Deva)*

Stages 1, 3 and 4 would take human-written inputs (`specs/`, `seed/patches/`,
`seed/tests/`) while the pipeline still automates analysis, rendering,
packaging, validation and evidence. This is weaker for the "automated factory"
claim and must be described honestly in the PPT. Decide by **Dec 5 morning**.

## 9. Open decisions

1. The final five features and the primary file for each (spread them: four of
   the current candidates would mostly edit `core.py`).
2. Model access: has anyone received organiser credentials? Which provider and
   limits? Does the hackathon allow other providers? *(verify rules)*
3. Harbor: installed version, exact commands for oracle and no-op runs, and
   whether Docker builds may use the network to clone Click. *(verify)*
4. Exact submission format and required files on the dashboard. *(verify)*
5. Packaging owner (stage 5) and report owner (stage 7).

## 10. Proposed repo layout

```
src/specmill/
  analyze_repo.py repro_check.py compare_evidence.py   (exist)
  specgen.py render_instruction.py solvegen.py testgen.py
  package_task.py validate.py llm.py cli.py            (todo)
specs/        feature specs (one JSON per task)
tasks/        generated Harbor task folders
evidence/     per-task logs, results, LLM call records
docs/         this document, analyzer evidence
tests/        pipeline tests
```
