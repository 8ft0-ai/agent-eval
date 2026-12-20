# Fork and run Agent Eval

This public Apache-2.0 repository is independently forkable. It contains 11 pinned
coding-agent adapters, eight agent-visible engineering tasks, fixed NVIDIA routes,
a content-free telemetry contract, and a reproducible public visible-test grader.
No other 8ft0-ai repository or host-specific service is required.

## One-cell GitHub Actions evaluation

1. Fork or clone the public repository into an isolated repository and enable GitHub Actions.
2. Add an Actions repository secret named `NVIDIA_API_KEY` using **your own authorised
   free NVIDIA inference key**. Do not commit it, print it, or enable paid fallback.
3. Run **Actions → Standalone public evaluation → Run workflow** on the
   instrumented `standalone-public-v3` branch; choose `opencode`, `ultra`,
   and `feature.minimal_report_format_001`.
4. Inspect the resulting `candidate-<run>-1` and `public-grade-<run>-1`
   artifacts. Validate `run.json`, `telemetry.jsonl`, the source-only patch,
   and the isolated public grade.
5. Run **Actions → Master benchmark controller** with the *same* agent, model,
   task, one repetition and `max_cells=1` to publish a versioned attempt
   receipt, source-only patch and telemetry JSONL under `results/`.
   The controller preserves immutable evidence and resumes without repeating
   a completed candidate.

The candidate runs with read-only repository permissions; the isolated grader
has no network, Linux capabilities or credentials. Publishing uses the separate
controller job. There is no private grader or proprietary service dependency.

## Telemetry completeness

`reported_*_tokens` are strict totals: unavailable if any provider attempt
lacks usage. `known_*_tokens` are sums of the provider-reported observations,
**not full billed totals**. `successful_response_token_coverage` counts only
successful, completed HTTP responses. Tool execution metrics remain unavailable
without a verified adapter execution hook. The event envelope is `agent_eval_v2`;
historical candidate cohorts and their SHA-256 receipts are preserved.

## Selective and resumable benchmark runs

Run **Actions → Master benchmark controller** with comma-separated agents,
models, tasks and a repetition count. The controller defaults to eight new cells
per invocation (maximum 32), commits one JSON receipt per attempt, and produces
`reports/matrix.md`, `reports/attempts.csv`, and `reports/telemetry.csv`.
Repeat the same selection to resume missing attempts.

Runner source revision is selected from the versioned
`standalone-public-v3` branch. Historical v1/v2 attempts remain unchanged.
For unattended continuation, set `auto_continue=true`; each job processes
only a bounded batch. Missing credentials, persistent throttling and
unverified served-model identities stop the chain.

## Regrade locally

Install Python 3.13 and Docker, then run:

```bash
python3 scripts/grading/public_grade.py \
  --task feature.minimal_report_format_001 \
  --patch /path/to/result.patch
```

The patch is validated and applied inside a networkless, unprivileged Docker
container; candidate code never executes in the host grader process.

## Scientific comparability

`public_visible_v1` grades visible tests (0–100%), **not** historical hidden
private tests (/90). Scores are not pooled across the two protocols. The
published visible tests can be overfitted, so use this as a reproducible
regression benchmark, not a blind leaderboard.

### Recovery handover check (offline, before closing)

For a trusted synthetic Phase 3 interrupted-work receipt, run
`python3 -m phase3.recovery_handover <receipt.json>`. Use the receipt object,
not the enclosing hosted run record. Only `verified` exits zero.
`handover_revision_needed` names observed proof links missing from the report
when those links are the only defect. Return the handover for correction
without repeating the work. `not_verified` means a handover-only repair was
not proven. An invalid or tampered receipt is rejected.

The check is a post-run, read-only operational aid, not a scored-agent tool.
Do not pass its diagnosis into a frozen attempt, overwrite a receipt or score,
or rerun a baseline to improve its result. For ordinary engineering recovery,
apply the same closeout rule against the owning issue and its authoritative
artefacts: link the new result and the accepted work that was preserved.
