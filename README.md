# Agent Eval

Reproducible, low-cost evaluation of AI coding agents and language models on frozen engineering tasks.

## Purpose

Run complete benchmarks or selected agent × model × task combinations, repeat experiments when useful, resume incomplete runs safely, and publish independently graded results.

The initial target is **11 agents × 5 models × 8 frozen tasks = 440 first-pass attempts**. The governing benchmark specification is [opencode-eval#110](https://github.com/8ft0-ai/opencode-eval/issues/110).

## Architecture

The preferred design is **one master controller**, plus reusable runner, independent grader and results publisher components. Execution is sequential by default; results must be saved after each completed attempt.

- **This repository (public):** intended home for the controller, public agent execution, configuration and sanitised results.
- **[agent-runner](https://github.com/8ft0-ai/agent-runner) (public):** existing, working GitHub-hosted execution. Preserve until migration is verified.
- **[opencode-eval](https://github.com/8ft0-ai/opencode-eval) (private):** existing independent grader, frozen private tests and historical results. Do not transfer hidden grading content into this public repository.

## Operating constraints

- Prefer free standard GitHub-hosted runners and genuinely free model inference. No paid inference fallback without authorisation.
- Preserve exact agent versions, requested and served model identities, task revisions, execution protocols and independent grading provenance.
- Run arbitrary slices and selected repetitions. Do not combine incompatible cohorts.
- Save immutable per-attempt evidence in Git and derive full coverage, task-level, reliability and efficiency reports.
- Missing and ungradeable results are **not** zero scores.
- Keep untrusted candidate execution isolated from write-capable credentials and private evaluation material.

## Status

**Public runner and serial controller migrated for validation.** The private grader remains pinned to the historical agent-runner; live execution from this repository must not be accepted as independently graded until the new repository SHA is explicitly admitted by the private grader. The new repository needs an NVIDIA_API_KEY GitHub Actions secret before live inference.

The current independently graded results remain in the [private #110 scoreboard](https://github.com/8ft0-ai/opencode-eval/blob/main/reports/issue110/results.md); existing evidence stays with its original source until safely migrated.
