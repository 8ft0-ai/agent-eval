# Standalone public-visible benchmark

Protocol: public_visible_v1 — visible-test pass percentage, **not** historical private /90.
Unattempted and ungradeable cells have no numerical score.

## Agent × model: graded / terminal / configured (8 first-pass tasks)

| Agent | ultra | lightning | bolt | super | minimax |
|---|---:|---:|---:|---:|---:|
| opencode | 1/2/3 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
| mini | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |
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

Instrumented: 0; historical/unavailable: 3.
Missing usage is unavailable, never treated as zero.

| ID | Provider attempts | Retries | Error rate | p50 ms | p95 ms | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
Input tokens per successfully graded task: unavailable (n=0).
Output tokens per successfully graded task: unavailable (n=0).

## Instrumentation and outcome coverage

| Agent | Attempts | Graded | Clean exits | LLM covered | Lifecycle covered | Tool execution covered |
|---|---:|---:|---:|---:|---:|---:|
| opencode | 3 | 1 | 1 | 0 | 0 | 0 |
| mini | 0 | 0 | 0 | 0 | 0 | 0 |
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
| 7b0bd5f2f0dc035c77945949 | opencode | ultra | feature.minimal_report_format_001 | 1 | dispatch_intent | — | — |
| ad6fe489f39f5ee804d06040 | opencode | ultra | feature.minimal_report_format_001 | 1 | setup_blocked | — | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46197607929) |
| d856bb82ad4e4bb434d1a5ef | opencode | ultra | feature.minimal_report_format_001 | 1 | graded | 5/5 | [run](https://github.com/8ft0-ai/agent-eval/actions/runs/46198532213) |
