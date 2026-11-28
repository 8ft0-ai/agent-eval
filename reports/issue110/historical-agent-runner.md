# Engineering matrix #110 — historical agent-runner cohort

> **Historical accepted cohort:** five independently graded first-pass attempts originally executed in `8ft0-ai/agent-runner`. These results are not silently pooled with new `agent-eval` runner attempts; source and grading revisions remain explicit.

Governing issue: https://github.com/8ft0-ai/opencode-eval/issues/110
Historical model-only scores: https://github.com/8ft0-ai/opencode-eval/blob/main/reports/issue104/results.md

Runner SHA: 33833f7d4580fe10c80a0bc2e75abf676254b095
Private grader SHA: 5b7213a29b8f72a354393557c5a2efd75ee22612
Mechanical points /90; ungradeable is not zero. Single attempts do not establish rankings.

## Agent by model: gradeable / attempted

| Agent | ultra | lightning | bolt | super | minimax |
|---|---:|---:|---:|---:|---:|
| opencode | 1/1 | 1/1 | 1/1 | 0/0 | 0/0 |
| mini | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 |
| cline | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| goose | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 |
| pi | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| copilot | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| claude | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| continue | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| qwen | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| codex | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| aider | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |

## Individual attempts

| Model | Agent | Task | Grade | Clean | Identity | Provider codes | Public run | Private grade |
|---|---|---|---:|---|---|---|---|---|
| bolt | opencode | root_cause.relay_request_correlation_001 | 90/90 | yes | exact | 200 | [run](https://github.com/8ft0-ai/agent-runner/actions/runs/46126084782) | [grade](https://github.com/8ft0-ai/opencode-eval/actions/runs/46126248064) |
| lightning | opencode | root_cause.relay_request_correlation_001 | 90/90 | yes | exact | 200 | [run](https://github.com/8ft0-ai/agent-runner/actions/runs/46125859051) | [grade](https://github.com/8ft0-ai/opencode-eval/actions/runs/46126023251) |
| ultra | goose | feature.minimal_report_format_001 | 90/90 | yes | exact | 200 | [run](https://github.com/8ft0-ai/agent-runner/actions/runs/46124895247) | [grade](https://github.com/8ft0-ai/opencode-eval/actions/runs/46125083121) |
| ultra | mini | root_cause.relay_request_correlation_001 | 90/90 | yes | exact | 200 | [run](https://github.com/8ft0-ai/agent-runner/actions/runs/46125463488) | [grade](https://github.com/8ft0-ai/opencode-eval/actions/runs/46125666164) |
| ultra | opencode | root_cause.relay_request_correlation_001 | 90/90 | yes | exact | 200 | [run](https://github.com/8ft0-ai/agent-runner/actions/runs/46125277906) | [grade](https://github.com/8ft0-ai/opencode-eval/actions/runs/46125417898) |

Absent combinations remain unscored. Historical cohorts are not combined.
