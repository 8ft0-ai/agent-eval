# Standalone public-visible benchmark

Protocol: public_visible_v1 — visible-test pass percentage, **not** historical private /90.
Unattempted and ungradeable cells have no numerical score.

## Agent × model: graded / terminal / configured (8 first-pass tasks)

| Agent | ultra | lightning | bolt | super | minimax |
|---|---:|---:|---:|---:|---:|
| opencode | 4/5/5 | 2/2/2 | 0/0/0 | 0/0/0 | 0/0/0 |
| mini | 2/2/2 | 2/2/2 | 0/0/0 | 0/0/0 | 0/0/0 |
| cline | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| goose | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| pi | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| copilot | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| claude | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| continue | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| qwen | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| codex | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| aider | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |

## LLM telemetry (instrumented attempts only)

Instrumented: 9; historical/unavailable: 2.
Missing usage is unavailable, never treated as zero.

| ID | Provider attempts | Retries | Error rate | p50 ms | p95 ms | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0681a993690cd64e9a743fcc | 21 | 0 | 0.0 | 732.0 | 11254.0 | 172799 | 8503 |
| 2daf93a536108eba00ce4228 | 13 | 0 | 0.0 | 647.0 | 12803.6 | 55419 | 7715 |
| 307c82e753599058e43dc029 | 40 | 0 | 0.025 | 493.0 | 2747.9 | — | — |
| 7b0bd5f2f0dc035c77945949 | 16 | 0 | 0.0 | 1369.0 | 5293.8 | 71643 | 2072 |
| 7bd0a7a16c8fc427c68bad61 | 16 | 0 | 0.0 | 2215.0 | 6658.2 | 72087 | 2220 |
| 9091fc246f76c7d934afb0c2 | 19 | 0 | 0.0 | 2273.0 | 7654.3 | 115223 | 3320 |
| ac1bec68e33353563ab4a177 | 25 | 1 | 0.04 | 1543.0 | 5854.6 | — | — |
| efdd1164d1051f70db65ca1c | 42 | 2 | 0.0476 | 826.0 | 3038.6 | — | — |
| f709cd26fd01c150e6806db7 | 25 | 0 | 0.0 | 1801.0 | 6945.6 | 179110 | 3914 |
Input tokens per successfully graded task: unavailable (n=9).
Output tokens per successfully graded task: unavailable (n=9).

## Instrumentation and outcome coverage

| Agent | Attempts | Graded | Clean exits | LLM covered | Lifecycle covered | Tool execution covered |
|---|---:|---:|---:|---:|---:|---:|
| opencode | 7 | 6 | 6 | 5 | 5 | 0 |
| mini | 4 | 4 | 4 | 4 | 4 | 0 |
| cline | 0 | 0 | 0 | 0 | 0 | 0 |
| goose | 0 | 0 | 0 | 0 | 0 | 0 |
| pi | 0 | 0 | 0 | 0 | 0 | 0 |
| copilot | 0 | 0 | 0 | 0 | 0 | 0 |
| claude | 0 | 0 | 0 | 0 | 0 | 0 |
| continue | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen | 0 | 0 | 0 | 0 | 0 | 0 |
| codex | 0 | 0 | 0 | 0 | 0 | 0 |
| aider | 0 | 0 | 0 | 0 | 0 | 0 |

## Attempts

| ID | Agent | Model | Task | Repeat | Status | Visible grade | Workflow |
|---|---|---|---|---:|---|---:|---|
| 0681a993690cd64e9a743fcc | opencode | lightning | root_cause.relay_request_correlation_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210194976) |
| 2daf93a536108eba00ce4228 | opencode | lightning | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210362254) |
| 307c82e753599058e43dc029 | mini | lightning | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210715246) |
| 7b0bd5f2f0dc035c77945949 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46208751657) |
| 7bd0a7a16c8fc427c68bad61 | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209636163) |
| 9091fc246f76c7d934afb0c2 | opencode | ultra | root_cause.relay_request_correlation_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209433393) |
| ac1bec68e33353563ab4a177 | mini | ultra | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209990140) |
| ad6fe489f39f5ee804d06040 | opencode | ultra | feature.minimal_report_format_001 | 1 | setup_blocked | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46197607929) |
| d856bb82ad4e4bb434d1a5ef | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46198532213) |
| efdd1164d1051f70db65ca1c | mini | lightning | root_cause.relay_request_correlation_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46210489619) |
| f709cd26fd01c150e6806db7 | mini | ultra | root_cause.relay_request_correlation_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46209775703) |
