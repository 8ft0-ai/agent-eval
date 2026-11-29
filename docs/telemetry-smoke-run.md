# One-shot Agent Eval #9 telemetry acceptance

This commit intentionally invokes the opt-in `[telemetry-smoke]` path in the existing
master controller. It selects exactly one independently graded scored attempt:

- Agent: `opencode`
- NVIDIA free model profile: `ultra`
- Task: `feature.minimal_report_format_001`
- Configuration: `telemetry-v2-smoke`
- Runner ref: `standalone-public-v2`
- Repetitions: 1; maximum new cells: 1; auto-continuation: disabled

The candidate has read-only permissions; the controller publishes verified
evidence using its separate GitHub Actions token. This does not start the
440-cell benchmark. Refer to Agent Eval #9 for the resulting workflow ID,
telemetry hash and acceptance verdict.
