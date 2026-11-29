# Agent Eval

Licensed under [Apache-2.0](LICENSE).

Standalone, public benchmark for AI coding agents and language models on frozen
engineering tasks. Fork this repository and run evaluations without access to
any other 8ft0-ai repository.

## Quick start

1. Fork this repository and enable GitHub Actions.
2. Configure repository Actions secret NVIDIA_API_KEY with your own authorised
   free NVIDIA inference credential.
3. Run Actions > Standalone public evaluation for one cell, or
   Actions > Master benchmark controller for a sequential resumable slice.
4. Inspect results/attempts and generated reports/matrix.md and
   reports/attempts.csv and reports/telemetry.csv. Source-only patches can be regraded with Docker.

[Standalone instructions](docs/STANDALONE.md)

## Components

- scripts/hosted-screen.py and scripts/install-screen-cli.sh — 11 pinned agents.
- tasks/engineering — eight frozen agent-visible tasks.
- scripts/grading — networkless, unprivileged public visible-test grader.
- scripts/matrix110/standalone.py — deterministic queue, resume, repeats,
  missing-only dispatch, git-backed receipts, complete coverage reports.
- .github/workflows/standalone-eval.yml — standard public GitHub runner.
- .github/workflows/matrix-controller.yml — master flow and results publisher.

The full first-pass matrix is 11 agents × 5 models × 8 tasks = 440 attempts.

## Scientific integrity and security

Public grading protocol public_visible_v1 measures published visible-test pass
percentage. Public tests may be overfitted. This is reproducible regression
evidence, not a blind hidden correctness benchmark.

The five historical 90/90 results were graded with private hidden checks and
remain [archived separately](reports/issue110/historical-agent-runner.md).
Do not combine the two grading protocols.

No private hidden tests, reference patches, paid fallback or private credentials
are included. The candidate runs with read-only GitHub permissions. The isolated
grader runs without network, Linux capabilities or secrets. The master controller
has write permission only for dispatch and results; it never executes candidate code.

Governing [issue #5](https://github.com/8ft0-ai/agent-eval/issues/5) and
[archived original specification](docs/legacy-issue110.md).

The current instrumented runner cohort is `standalone-public-v3`. Strict per-attempt
provider token totals remain unavailable when usage is missing; reports additionally
expose provider-reported known subtotals and successful-response coverage.
