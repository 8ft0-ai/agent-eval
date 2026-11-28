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

**Public runner and serial controller migrated and tested.** The independent private grader explicitly admits the frozen `agent-eval` runner at `runner-110-v1` (`a22e0224`), while preserving historical source admission. The master controller executes pinned-tag workflows even as `main` changes for reporting.

**Live inference is not yet accepted from this repository:** `NVIDIA_API_KEY` has not been provisioned for its Actions workflow; automated credential transfer was blocked by host safety controls. Until that secret is configured and a live candidate and private grade both pass, the original `agent-runner` remains the proven execution path.

See the [five accepted legacy pilot records](reports/issue110/historical-agent-runner.md) and their original run/grade links.

The current independently graded results remain in the [private #110 scoreboard](https://github.com/8ft0-ai/opencode-eval/blob/main/reports/issue110/results.md); existing evidence stays with its original source until safely migrated.
