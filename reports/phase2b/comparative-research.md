# Phase 2B: Codex and Claude Code on NVIDIA Build

**Candidate for independent scientific acceptance.** Governing issue: [#101](https://github.com/8ft0-ai/agent-eval/issues/101). This report changes neither the frozen runner nor any observations or grades.

## Cohort and reconciliation

Eight original Phase 2 tasks, one first-pass attempt per task in each of four hosted configurations. All 32 NVIDIA attempts reached a terminal disposition. Twenty-nine have numerical grades and three have documented no-score dispositions; none are pending. The 16 native-subscription attempts were owner-deferred (not attempted or counted as failures). All 96 original Phase 2 attempts remain unchanged.

Frozen runner: `f641c45193c84ace0e07e439c7879c3e5029b056` ([PR #102](https://github.com/8ft0-ai/agent-eval/pull/102)). Release SHA-256: `f3891f2d0a8c5e567d86dde6ba89b7c3eb8078959ac3c6dac2cd2510fb48d5a8`. Evaluator SHA-256: `771ae68c77c8d9a916e793928c800370c1d6418ec059b201a8877cc7b50525e1`. See the [binding and grading closeout](https://github.com/8ft0-ai/agent-eval/issues/101#issuecomment-7875397257). Recovery used only retained first-pass outputs; no candidate rerun, revised rubric or score imputation.

| Harness / route | Scored / attempted | Confirmed full and clean | Clean exits | Median observed score | Mean score bounds over all 8 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Claude Code / Super | 8/8 | 4/8 | 8/8 | 87.5 | 65.63–65.63 |
| Claude Code / Ultra | 6/8 | 1/8 | 7/8 | 50 | 31.25–56.25 |
| Codex / Super | 7/8 | 2/8 | 8/8 | 50 | 50.00–62.50 |
| Codex / Ultra | 8/8 | 2/8 | 8/8 | 50 | 53.13–53.13 |

Bounds assign hypothetical 0 or 100 to missing grades solely for sensitivity, not as grades. The Claude/Ultra accounting timeout lacks a numerical grade and cannot become a confirmed clean success. The two observation-unverified clean attempts (Claude/Ultra and Codex/Super) remain unresolved as to correctness, but not pending grading. Allowing each to have been fully correct yields operational full-and-clean ranges of 4, 1–2, 2–3 and 2 successes out of 8, respectively.

| Harness / route | Median clean-exit duration, seconds | Median reported tokens, clean and covered | Token sample |
| --- | ---: | ---: | ---: |
| Claude Code / Super | 286.26 | 88,000 | 8 |
| Claude Code / Ultra | 430.64 | 432,635 | 7 |
| Codex / Super | 320.01 | 146,970 | 8 |
| Codex / Ultra | 282.55 | 379,402 | 8 |

The timing and token cohorts include clean attempts regardless of score, including clean no-scores; the timeout is excluded from these medians but retained in all attempted denominators. Token rows require full successful-response usage coverage and use reported total tokens. They are not billed usage, cost per verified success, or proof of any account balance. The campaign authorised A$0 additional expenditure and no paid fallback.

## Matched tasks and interpretation

Complete-case, task-paired grade comparisons (first configuration wins / ties / losses):

- Claude Code Super versus Codex Super: 3/2/2 on seven jointly graded tasks, median difference 0 points.
- Claude Code Super versus Claude Code Ultra: 4/0/2 on six, median difference +37.5.
- Codex Super versus Codex Ultra: 4/1/2 on seven, median difference +25.
- Claude Code Ultra versus Codex Ultra: 1/3/2 on six, median difference 0.

These are descriptive, not independent replications or estimates for other tasks. Claude Code/Super is the strongest new screening candidate: four observed full and clean successes and the lowest observed median reported tokens. It is not a demonstrated general harness winner. Codex/Super vs Codex/Ultra remains sensitive to the missing grade if comparing all-attempt means; observed paired patterns are not causal. No reliable cost or precise efficiency gain is claimed.

Super was requested as `nvidia/nemotron-3.5-super-vl-120b-a12b` and reported under a different provider alias on the recorded runs; treat it as an observed route rather than confirmed exact checkpoint identity. Ultra's reported model matched the requested `nvidia/nemotron-3-ultra-550b-a55b` string where reported; that string is not proof of immutable weights.

## Relation to accepted Phase 2

The [accepted Phase 2 report](../phase2/comparative-research.md) records 18 confirmed full and clean out of 96, 57 numerical scores, and 28 unresolved independent grades, plus separately classified historical ungradeable and execution failures. Prior OpenCode/Super and DeepSeek/Super each achieved 4/8 confirmed full and clean. Claude Code/Super matched that observed count in the newer cohort and is a useful challenger, not grounds to replace the prior provisional defaults. Run timing, provider conditions, measurement and missingness differ across cohorts, so do not pool estimates or attribute the difference in grading completeness to any single change. Nothing here revises the Phase 2 baseline or qualifies Lightning or native subscriptions.

Keep the campaign-specific closeout guard and use explicit terminal-versus-graded reconciliation in future campaigns. Integrating that guard into the shared runner is separate engineering work; this report does not claim it shipped. Before any broader ranking, prioritise deterministic callback evidence and independently verifiable route identity over more runs.
