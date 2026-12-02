# SpecMill — Organiser Intent and Judging Requirements

**Competition:** Innodata AI Hackathon 2026  
**Track:** Track 1 — Coding Task Factory  
**Team:** SpecMill  
**Target demonstration repository:** pallets/click — Click 8.5.1

This document consolidates the participant's handwritten notes from the Intro & Problem Statement Explainer Session, the official problem-statement slide, and the official evaluation-criteria slide.

It is a guiding document for all major engineering and implementation decisions.

---

# 1. Understanding the Challenge

## 1.1 Central Problem

The challenge is about answering:

How can we automatically create realistic software-development tasks?

The goal is to build a reusable task-generation strategy or factory that can analyse a supplied working software repository and create realistic feature-development tasks suitable for evaluating AI coding systems.

The focus is not merely on generating tasks. The focus is on building the factory or reusable pipeline that makes reliable task generation possible.

## 1.2 Important Characteristics

Tasks should be:

- Clear.
- Solvable.
- Testable.
- Reliable.
- Realistic.
- Suitable for evaluating AI coding capabilities.

The factory should be reusable rather than hard-coded as one fixed pipeline for one specific repository.

Click 8.5.1 is our selected demonstration repository. The factory's architecture should avoid unnecessary Click-specific assumptions.

---

# 2. Anatomy of a Task

The explainer-session notes identify three essential components.

## 2.1 Requirements

Describe what needs to be implemented.

Requirements must communicate the expected functionality and behaviour clearly.

Example from the session notes:

A shopping website needs voucher handling to implement discounts for selected products.

A good requirement should explain what the feature must do, including relevant rules and expected behaviour.

## 2.2 Reference Code

The reference code represents the implementation of the requirement.

It demonstrates that the requested feature can be implemented in the selected repository.

## 2.3 Tests

Tests provide evidence that the implementation satisfies the requirement.

They must establish that:

- The implementation satisfies the feature requirements.
- Missing or incorrect feature behaviour is detected.
- Existing functionality continues to work.

The official task description reinforces these three components: clear and achievable requirements, reference implementation, and tests.

---

# 3. Real-World Use Cases Discussed

The explainer-session notes record three examples.

## 3.1 Princeton — SWE-bench

Notes recorded:

- More than 2,000 GitHub issues.
- The task-generation challenge involves coming up with tasks and fixes from repository issues.

The example illustrates how real software repositories and their development histories can provide realistic engineering contexts.

## 3.2 OpenAI — Coding Model Evaluation

Notes recorded:

- Validating the performance of AI models when performing coding tasks.
- A concern that much of the information and data used to train models is already available online.
- The need for meaningful evaluation rather than relying on familiar or potentially exposed material.

The broader motivation is to create useful tasks for evaluating actual coding capabilities.

## 3.3 LiveCodeBench — UC Berkeley

Notes recorded:

- Benchmarking AI models.
- Evaluating models against different risks.
- Using specific tasks for benchmarking newer AI models.

The central idea is that task selection and quality matter when measuring AI coding performance.

These are examples discussed during the session. SpecMill is not required to recreate these existing benchmarking systems.

---

# 4. Reusable Pipeline Philosophy

An important point from the explainer session:

The pipeline does not have to be one fixed pipeline for one specific repository.

The emphasis is on the reusable factory that can be built.

SpecMill should therefore separate:

1. General task-factory capabilities.
2. Repository-specific analysis and execution.
3. Task generation and packaging.
4. Validation and evidence collection.

Click 8.5.1 is the first target used to demonstrate this approach.

The architecture should avoid hard-coding Click-specific assumptions into the entire factory.

The competition requires selecting one of the designated repositories as the task-generation foundation. Generalising the architecture must not change that requirement.

---

# 5. Meaningful Task Variation

The session notes distinguish between acceptable and weak variation.

Example:

- A Black Friday sale scenario.
- A Christmas holiday sale scenario.

These may be different contexts, but changing the context alone does not necessarily create meaningfully different engineering tasks.

Meaningful variation should involve differences in:

- Behaviour.
- Functional requirements.
- Rules and constraints.
- Interactions.
- Engineering logic.

The five generated tasks must not simply be differently worded versions of the same feature.

SpecMill should evaluate task variation before accepting the final set of five tasks.

---

# 6. Feature Test Integrity

A particularly important instruction recorded in the session notes:

When the implementation is removed, the corresponding feature tests should fail.

This is a critical acceptance criterion for every generated task.

| Repository state | Feature tests | Regression tests |
|---|---|---|
| Original baseline without the feature | Fail | Pass |
| Reference implementation applied | Pass | Pass |
| Feature implementation deliberately removed | Fail | Pass, ideally |

Tests must verify observable behaviour rather than merely checking whether a file, method or class exists.

The first two scenarios correspond to the official Harbor NOP and Oracle validation matrix.

The third is an additional mutation-testing acceptance check.

---

# 7. Official Evaluation Criteria

The official Track 1 evaluation slide specifies five categories.

| Evaluation criterion | Weight |
|---|---:|
| Working implementation and repeatability | 25% |
| Validity and validation evidence | 25% |
| Meaningful variation | 20% |
| Original approach and engineering judgement | 15% |
| Practical impact and communication | 15% |
| **Total** | **100%** |

## 7.1 Working Implementation and Repeatability — 25%

Official slide:

"Pipeline runs end to end on the supplied repository and generates beyond one hand-prepared example."

SpecMill implications:

- The complete pipeline must execute successfully.
- It must operate on the supplied repository.
- It must generate multiple tasks automatically.
- It must demonstrate that generation is not dependent on one manually prepared example.
- Execution should be repeatable.

## 7.2 Validity and Validation Evidence — 25%

Official slide:

"Tasks are solvable; reference implementations pass; feature tests detect missing or wrong behaviour; regression checks protect existing functionality."

SpecMill implications:

- Requirements must be achievable.
- Reference implementations must work.
- Feature tests must detect missing or incorrect behaviour.
- Regression tests must protect existing functionality.
- Validation results must be recorded and demonstrable.

## 7.3 Meaningful Variation — 20%

Official slide:

"Tasks differ in behaviour, rules or interactions, not just wording or names."

SpecMill implications:

- Compare actual feature behaviour.
- Identify overlapping requirements.
- Reject superficial variations.
- Demonstrate the substantive differences among all five generated tasks.

## 7.4 Original Approach and Engineering Judgement — 15%

Official slide:

"Design choices, sensible scope, responsible use of resources and honest statement of limitations."

SpecMill implications:

- Make defensible architecture decisions.
- Avoid unnecessary complexity.
- Use models, APIs and computing resources responsibly.
- Document assumptions and limitations honestly.
- Do not exaggerate automation or novelty.

## 7.5 Practical Impact and Communication — 15%

Official slide:

"Value for evaluating AI coding systems; clarity of the demo."

SpecMill implications:

- Explain why generated tasks are useful for AI coding evaluation.
- Demonstrate meaningful feature-development challenges.
- Make the complete workflow understandable.
- Communicate actual results instead of unsupported performance claims.

---

# 8. Official Problem Statement — Key Expectations

The official problem-statement slide specifies:

1. Use a supplied working software repository and task interface.
2. Build one reusable strategy for generating realistic feature-development tasks.
3. Generate tasks suitable for evaluating AI coding systems.
4. Each task package must contain clear, achievable requirements.
5. Each task package must include a reference implementation.
6. Tests must verify the new feature while protecting existing functionality.
7. Packages must identify their starting repository version.
8. Packages must follow the supplied task interface.
9. Reference implementations and tests must work with the repository's language, framework, dependencies and execution environment.
10. Validation evidence must demonstrate requirement satisfaction, detection of missing or incorrect behaviour, and regression protection.

---

# 9. Engineering Decisions Derived from the Session

The following are SpecMill design decisions based on the session notes and official slides.

| Area | Engineering decision |
|---|---|
| Factory design | Build a reusable repository-to-task generation pipeline. |
| Repository handling | Keep repository-specific logic separated from the general factory. |
| Requirements | Generate clear, achievable and behaviour-focused specifications. |
| Real-world relevance | Give every task a credible software-development context. |
| Reference implementation | Produce an independently verifiable implementation for each task. |
| Feature testing | Tests must detect missing or incorrect feature behaviour. |
| Regression testing | Protect existing repository functionality. |
| Mutation testing | Deliberately remove or break features to verify test sensitivity. |
| Task variation | Compare behavioural and engineering differences, not wording. |
| Repeatability | Preserve execution records and demonstrate repeated generation. |
| Validation | Use Harbor-compatible validation and retain evidence. |
| Communication | Demonstrate the factory operating end-to-end. |

---

# 10. Decision-Making Framework

Every major engineering decision must be assessed from three perspectives.

### Judge

- Does this improve the score against the official evaluation criteria?
- Is the contribution meaningful?
- Can the team demonstrate evidence?
- Does it improve task quality or novelty?

### Organiser

- Does it follow the official problem statement?
- Does it comply with the designated repository and task-interface requirements?
- Are tasks valid, solvable and testable?
- Does the implementation respect Harbor requirements?

### Winning Competitor

- Does it differentiate SpecMill?
- Is the engineering defensible?
- Is the approach reusable?
- Can the team demonstrate it reliably?
- Are the claims supported by actual results?

Official requirements must take priority over optional enhancements.

---

# 11. Source and Interpretation Notes

This document uses three source categories.

**A. Participant's handwritten notes**

Transcribed and organised from the four pages of notes recorded during the Intro & Problem Statement Explainer Session.

Some wording has been clarified for readability. Ambiguous statements have not been treated as verified technical requirements.

**B. Official problem-statement slide**

Used for the task-factory objective, task anatomy, repository version identification, reference implementation and test expectations.

**C. Official evaluation-criteria slide**

Used for the five evaluation categories and their exact percentage weights.

The official Participant Guide and Technical Specifications remain the authority for detailed repository restrictions, Harbor compatibility, task package structure, validation commands, security restrictions and submission deliverables.

When a handwritten shorthand note appears to conflict with a formal requirement, the formal requirement takes precedence.

---

# 12. Guiding Principle

SpecMill must not become a script that creates five folders containing generated descriptions and code.

It must be a reusable engineering task factory that transforms a real software repository into realistic, distinct, achievable and verifiable coding challenges.

The factory itself must work repeatedly, and the evidence must demonstrate that the generated tasks genuinely test whether an AI coding system can implement the requested functionality without breaking existing behaviour.